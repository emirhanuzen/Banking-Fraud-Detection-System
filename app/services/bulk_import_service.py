"""Toplu islem yukleme servisi (JSON dizisi ve CSV dosyasi).

Buradaki kod hem senkron testlerde hem de Celery worker'i icinde ayni sekilde
calisir; HTTP'ye dair hicbir bilgi icermez. Buyuk CSV dosyalari bellege tek
seferde alinmaz, pandas ile parcali (chunk) okunur.
"""
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.schemas.transaction import BulkItemError, TransactionCreate
from app.services import transaction_service

# CSV'de tanidigimiz sutunlar; digerleri yok sayilir.
CSV_COLUMNS = (
    "account_id",
    "amount",
    "transaction_type",
    "location",
    "ip_address",
    "timestamp",
)
REQUIRED_CSV_COLUMNS = ("account_id", "amount", "transaction_type")

# Sonuc kaydinin sisemesini onlemek icin raporlanan hata sayisi sinirlanir.
MAX_REPORTED_ERRORS = 100


class CsvFormatError(Exception):
    """CSV dosyasi beklenen sutunlari icermiyor."""


class ImportSummary:
    """Parca parca ilerleyen yuklemenin toplam sonucu."""

    def __init__(self, track_ids: bool = True) -> None:
        # Cok buyuk CSV dosyalarinda id listesi gereksiz yere bellekte buyumesin
        self.track_ids = track_ids
        self.total = 0
        self.created = 0
        self.failed = 0
        self.created_ids: list[int] = []
        self.errors: list[BulkItemError] = []

    def add_error(self, error: BulkItemError) -> None:
        self.failed += 1
        if len(self.errors) < MAX_REPORTED_ERRORS:
            self.errors.append(error)

    def as_dict(self, include_ids: bool = True) -> dict[str, Any]:
        result: dict[str, Any] = {
            "total": self.total,
            "created": self.created,
            "failed": self.failed,
            "errors": [error.model_dump() for error in self.errors],
            "errors_truncated": self.failed > len(self.errors),
        }
        if include_ids and self.track_ids:
            result["created_ids"] = self.created_ids
        return result


def _validation_detail(exc: ValidationError) -> str:
    """Pydantic hatasini tek satirlik okunabilir bir mesaja cevirir."""
    parts = []
    for error in exc.errors():
        field = ".".join(str(item) for item in error["loc"]) or "kayit"
        parts.append(f"{field}: {error['msg']}")
    return "; ".join(parts)


def _to_int(value: Any) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return 0


def import_records(
    db: Session,
    records: list[dict[str, Any]],
    summary: ImportSummary,
    offset: int = 0,
) -> list[int]:
    """Sozluk listesini dogrular, gecerli olanlari veritabanina yazar.

    `offset` CSV'de kacinci satirdan devam edildigini bildirir; boylece hata
    raporundaki sira numaralari dosyanin tamamina gore verilir. Donen deger bu
    partide olusturulan islem id'leridir.
    """
    summary.total += len(records)

    payloads: list[TransactionCreate] = []
    payload_rows: list[int] = []
    for position, record in enumerate(records):
        try:
            payloads.append(TransactionCreate(**record))
            payload_rows.append(offset + position)
        except ValidationError as exc:
            summary.add_error(
                BulkItemError(
                    index=offset + position,
                    account_id=_to_int(record.get("account_id")),
                    detail=_validation_detail(exc),
                )
            )

    if not payloads:
        return []

    result = transaction_service.create_transactions_bulk(db, payloads)
    summary.created += result.created
    if summary.track_ids:
        summary.created_ids.extend(result.created_ids)
    for error in result.errors:
        # Servis kendi listesine gore index verir; dosya sirasina cevriliyor.
        summary.add_error(error.model_copy(update={"index": payload_rows[error.index]}))
    return result.created_ids


def _clean_chunk(chunk: pd.DataFrame) -> list[dict[str, Any]]:
    """Sozluk listesi uretir; bos hucreleri (NaN / bosluk) tamamen atar.

    Bos hucre anahtar olarak gonderilirse Pydantic NaN'i gecersiz deger sayar;
    bu yuzden anahtar hic konulmaz ve semadaki varsayilan deger devreye girer.
    """
    records: list[dict[str, Any]] = []
    for row in chunk.to_dict(orient="records"):
        record: dict[str, Any] = {}
        for key, value in row.items():
            if value is None or pd.isna(value):
                continue
            if isinstance(value, str):
                value = value.strip()
                if not value:
                    continue
            record[key] = value
        records.append(record)
    return records


def iter_csv_chunks(
    file_path: str | Path, chunk_size: int | None = None
) -> Iterator[list[dict[str, Any]]]:
    """CSV dosyasini parcali okur; her parca sozluk listesi olarak doner.

    Tum sutunlar metin olarak okunur: tutarlar float'a cevrilirse kurus
    hassasiyeti kaybolabilir, Decimal donusumunu Pydantic yapsin diye.
    """
    chunk_size = chunk_size or settings.CSV_CHUNK_SIZE
    header = pd.read_csv(file_path, nrows=0, dtype=str)
    columns = {str(column).strip() for column in header.columns}
    missing = [column for column in REQUIRED_CSV_COLUMNS if column not in columns]
    if missing:
        raise CsvFormatError(
            "CSV dosyasinda zorunlu sutun(lar) eksik: " + ", ".join(missing)
        )

    usable = [column for column in CSV_COLUMNS if column in columns]
    reader = pd.read_csv(file_path, dtype=str, usecols=usable, chunksize=chunk_size)
    for chunk in reader:
        yield _clean_chunk(chunk)


def import_csv(
    db: Session,
    file_path: str | Path,
    chunk_size: int | None = None,
    on_chunk: Callable[[ImportSummary, list[int]], None] | None = None,
) -> ImportSummary:
    """CSV dosyasindaki islemleri parca parca okuyup kaydeder.

    `on_chunk` her parca yazildiktan sonra cagrilir; ilerleme bildirmek ve
    olusan islemleri sahtecilik analizine gondermek icin kullanilir.
    """
    summary = ImportSummary(track_ids=False)
    offset = 0
    for records in iter_csv_chunks(file_path, chunk_size):
        created_ids = import_records(db, records, summary, offset=offset)
        offset += len(records)
        if on_chunk is not None:
            on_chunk(summary, created_ids)
    return summary
