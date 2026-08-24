"""Toplu yukleme servisi (JSON dizisi ve CSV) birim testleri.

Bu kod Celery worker'i icinde calisan koddur; testte HTTP olmadan dogrudan
cagrilir.
"""
import pytest
from sqlalchemy.orm import Session

from app.models.enums import AccountStatus
from app.models.transaction import Transaction
from app.schemas.transaction import TransactionCreate
from app.services import bulk_import_service, transaction_service


def _kayit(account_id: int, **degisiklikler) -> dict:
    kayit = {"account_id": account_id, "amount": "100.00", "transaction_type": "yatirma"}
    kayit.update(degisiklikler)
    return kayit


def test_gecerli_kayitlar_yazilir(db: Session, hesap_olustur) -> None:
    hesap = hesap_olustur()
    ozet = bulk_import_service.ImportSummary()
    olusanlar = bulk_import_service.import_records(
        db, [_kayit(hesap.id), _kayit(hesap.id, amount="250.00")], ozet
    )

    assert ozet.total == 2
    assert ozet.created == 2
    assert ozet.failed == 0
    assert len(olusanlar) == 2
    assert db.query(Transaction).count() == 2


def test_olmayan_hesap_atlanir_digerleri_yazilir(db: Session, hesap_olustur) -> None:
    """Tek bir hatali kayit yuzunden butun parti reddedilmez."""
    hesap = hesap_olustur()
    ozet = bulk_import_service.ImportSummary()
    bulk_import_service.import_records(db, [_kayit(hesap.id), _kayit(999999)], ozet)

    assert ozet.created == 1
    assert ozet.failed == 1
    assert ozet.errors[0].index == 1
    assert "Hesap bulunamadi" in ozet.errors[0].detail


def test_donmus_hesabin_kayitlari_reddedilir(db: Session, hesap_olustur) -> None:
    donmus = hesap_olustur(status=AccountStatus.DONDURULDU)
    ozet = bulk_import_service.ImportSummary()
    bulk_import_service.import_records(db, [_kayit(donmus.id)], ozet)

    assert ozet.created == 0
    assert ozet.failed == 1
    assert "donduruldu" in ozet.errors[0].detail


def test_gecersiz_kayit_dogrulama_hatasi_verir(db: Session, hesap_olustur) -> None:
    hesap = hesap_olustur()
    ozet = bulk_import_service.ImportSummary()
    bulk_import_service.import_records(
        db, [_kayit(hesap.id, amount="-5"), _kayit(hesap.id, transaction_type="havale")], ozet
    )

    assert ozet.created == 0
    assert ozet.failed == 2
    assert "amount" in ozet.errors[0].detail


def test_hata_sirasi_dosya_satirina_gore_verilir(db: Session, hesap_olustur) -> None:
    """offset verildiginde hata indeksleri dosyanin tamamina gore raporlanir."""
    hesap = hesap_olustur()
    ozet = bulk_import_service.ImportSummary()
    bulk_import_service.import_records(db, [_kayit(hesap.id), _kayit(999999)], ozet, offset=100)
    assert ozet.errors[0].index == 101


def test_ozet_sozluge_cevrilir(db: Session, hesap_olustur) -> None:
    hesap = hesap_olustur()
    ozet = bulk_import_service.ImportSummary()
    bulk_import_service.import_records(db, [_kayit(hesap.id)], ozet)

    sozluk = ozet.as_dict()
    assert sozluk["total"] == 1 and sozluk["created"] == 1
    assert sozluk["errors_truncated"] is False
    assert "created_ids" in sozluk
    assert "created_ids" not in ozet.as_dict(include_ids=False)


# --- CSV ---------------------------------------------------------------------


def _csv_yaz(tmp_path, icerik: str):
    dosya = tmp_path / "islemler.csv"
    dosya.write_text(icerik, encoding="utf-8")
    return dosya


def test_csv_dosyasi_okunur_ve_yazilir(db: Session, hesap_olustur, tmp_path) -> None:
    hesap = hesap_olustur()
    dosya = _csv_yaz(
        tmp_path,
        "account_id,amount,transaction_type,location\n"
        f"{hesap.id},100.00,yatirma,Istanbul/TR\n"
        f"{hesap.id},250.50,cekme,Ankara/TR\n",
    )

    ozet = bulk_import_service.import_csv(db, dosya)
    assert ozet.total == 2
    assert ozet.created == 2
    islemler = db.query(Transaction).order_by(Transaction.id).all()
    assert [str(islem.amount) for islem in islemler] == ["100.00", "250.50"]
    assert islemler[1].location == "Ankara/TR"


def test_csv_parcali_okunur_ve_ilerleme_bildirilir(
    db: Session, hesap_olustur, tmp_path
) -> None:
    """Buyuk dosyalar bellege sigsin diye parca parca islenir."""
    hesap = hesap_olustur()
    satirlar = "".join(f"{hesap.id},10.00,yatirma\n" for _ in range(10))
    dosya = _csv_yaz(tmp_path, "account_id,amount,transaction_type\n" + satirlar)

    ilerleme: list[int] = []
    ozet = bulk_import_service.import_csv(
        db, dosya, chunk_size=4, on_chunk=lambda o, ids: ilerleme.append(o.total)
    )

    assert ozet.created == 10
    assert ilerleme == [4, 8, 10]


def test_csv_bos_hucreler_varsayilana_dusulur(
    db: Session, hesap_olustur, tmp_path
) -> None:
    hesap = hesap_olustur()
    dosya = _csv_yaz(
        tmp_path,
        f"account_id,amount,transaction_type,location\n{hesap.id},100.00,yatirma,\n",
    )
    ozet = bulk_import_service.import_csv(db, dosya)
    assert ozet.created == 1
    assert db.query(Transaction).one().location is None


def test_zorunlu_sutun_eksikse_hata_verir(db: Session, tmp_path) -> None:
    dosya = _csv_yaz(tmp_path, "account_id,amount\n1,100.00\n")
    with pytest.raises(bulk_import_service.CsvFormatError) as hata:
        bulk_import_service.import_csv(db, dosya)
    assert "transaction_type" in str(hata.value)


def test_kurus_hassasiyeti_korunur(db: Session, hesap_olustur, tmp_path) -> None:
    """Tutarlar float'a cevrilmeden Decimal olarak okunmali."""
    hesap = hesap_olustur()
    dosya = _csv_yaz(
        tmp_path, f"account_id,amount,transaction_type\n{hesap.id},1234567.89,cekme\n"
    )
    bulk_import_service.import_csv(db, dosya)
    assert str(db.query(Transaction).one().amount) == "1234567.89"


# --- Servis katmani ----------------------------------------------------------


def test_toplu_olusturma_ozeti_dondurur(db: Session, hesap_olustur) -> None:
    hesap = hesap_olustur()
    donmus = hesap_olustur(status=AccountStatus.DONDURULDU)
    sonuc = transaction_service.create_transactions_bulk(
        db,
        [
            TransactionCreate(**_kayit(hesap.id)),
            TransactionCreate(**_kayit(donmus.id)),
            TransactionCreate(**_kayit(999999)),
        ],
    )

    assert sonuc.total == 3
    assert sonuc.created == 1
    assert sonuc.failed == 2
    assert len(sonuc.created_ids) == 1
    assert {hata.index for hata in sonuc.errors} == {1, 2}
