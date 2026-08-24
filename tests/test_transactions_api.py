"""Islem (Transaction) endpoint'leri ve is kurallari entegrasyon testleri."""
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.models.enums import AccountStatus

API = settings.API_V1_PREFIX


def _islem(account_id: int, **degisiklikler) -> dict:
    govde = {"account_id": account_id, "amount": "150.75", "transaction_type": "yatirma"}
    govde.update(degisiklikler)
    return govde


def test_analist_islem_olusturur_ve_analiz_kuyruga_girer(
    client: TestClient, analist_basliklari, hesap_olustur, sahte_kuyruk
) -> None:
    hesap = hesap_olustur()
    yanit = client.post(
        f"{API}/transactions", json=_islem(hesap.id), headers=analist_basliklari
    )
    assert yanit.status_code == 201
    govde = yanit.json()
    assert govde["account_id"] == hesap.id
    assert govde["status"] == "beklemede"

    # Kural motoru istegi bekletmemeli: analiz Celery'ye devredilir.
    gorevler = [ad for ad, _, _ in sahte_kuyruk["gorevler"]]
    assert gorevler == ["analyze_transaction_task"]


def test_islem_olusturma_tokensiz_401(client: TestClient, hesap_olustur) -> None:
    hesap = hesap_olustur()
    assert client.post(f"{API}/transactions", json=_islem(hesap.id)).status_code == 401


def test_izleyici_islem_olusturamaz(
    client: TestClient, izleyici_basliklari, hesap_olustur
) -> None:
    hesap = hesap_olustur()
    yanit = client.post(
        f"{API}/transactions", json=_islem(hesap.id), headers=izleyici_basliklari
    )
    assert yanit.status_code == 403


def test_olmayan_hesaba_islem_404(client: TestClient, analist_basliklari) -> None:
    yanit = client.post(f"{API}/transactions", json=_islem(999999), headers=analist_basliklari)
    assert yanit.status_code == 404


def test_donmus_hesaba_islem_409(
    client: TestClient, analist_basliklari, hesap_olustur, sahte_kuyruk
) -> None:
    """Is kurali: donduruldu durumundaki hesap yeni islem kabul etmez."""
    hesap = hesap_olustur(status=AccountStatus.DONDURULDU)
    yanit = client.post(
        f"{API}/transactions", json=_islem(hesap.id), headers=analist_basliklari
    )
    assert yanit.status_code == 409
    assert hesap.account_number in yanit.json()["detail"]
    assert sahte_kuyruk["gorevler"] == []


@pytest.mark.parametrize("tutar", ["0", "-5.00"])
def test_sifir_veya_negatif_tutar_reddedilir(
    client: TestClient, analist_basliklari, hesap_olustur, tutar: str
) -> None:
    hesap = hesap_olustur()
    yanit = client.post(
        f"{API}/transactions", json=_islem(hesap.id, amount=tutar), headers=analist_basliklari
    )
    assert yanit.status_code == 422


def test_gecersiz_islem_tipi_reddedilir(
    client: TestClient, analist_basliklari, hesap_olustur
) -> None:
    hesap = hesap_olustur()
    yanit = client.post(
        f"{API}/transactions",
        json=_islem(hesap.id, transaction_type="havale"),
        headers=analist_basliklari,
    )
    assert yanit.status_code == 422


def test_islemler_listelenir_ve_filtrelenir(
    client: TestClient, izleyici_basliklari, hesap_olustur, islem_ekle
) -> None:
    from app.models.enums import TransactionType

    birinci = hesap_olustur()
    ikinci = hesap_olustur()
    islem_ekle(birinci, amount="100.00", transaction_type=TransactionType.YATIRMA)
    islem_ekle(birinci, amount="200.00", transaction_type=TransactionType.CEKME)
    islem_ekle(ikinci, amount="300.00")

    tumu = client.get(f"{API}/transactions", headers=izleyici_basliklari)
    assert tumu.status_code == 200
    assert len(tumu.json()) == 3

    hesaba_gore = client.get(
        f"{API}/transactions", params={"account_id": birinci.id}, headers=izleyici_basliklari
    )
    assert len(hesaba_gore.json()) == 2

    tipe_gore = client.get(
        f"{API}/transactions", params={"type": "cekme"}, headers=izleyici_basliklari
    )
    assert [islem["amount"] for islem in tipe_gore.json()] == ["200.00"]


def test_islem_detayi_ve_404(
    client: TestClient, izleyici_basliklari, hesap_olustur, islem_ekle
) -> None:
    islem = islem_ekle(hesap_olustur())
    assert client.get(f"{API}/transactions/{islem.id}", headers=izleyici_basliklari).status_code == 200
    assert client.get(f"{API}/transactions/999999", headers=izleyici_basliklari).status_code == 404


def test_islem_durumu_guncellenir(
    client: TestClient, analist_basliklari, hesap_olustur, islem_ekle
) -> None:
    islem = islem_ekle(hesap_olustur())
    yanit = client.patch(
        f"{API}/transactions/{islem.id}", json={"status": "onaylandi"}, headers=analist_basliklari
    )
    assert yanit.status_code == 200
    assert yanit.json()["status"] == "onaylandi"


def test_izleyici_islem_durumu_guncelleyemez(
    client: TestClient, izleyici_basliklari, hesap_olustur, islem_ekle
) -> None:
    islem = islem_ekle(hesap_olustur())
    yanit = client.patch(
        f"{API}/transactions/{islem.id}",
        json={"status": "onaylandi"},
        headers=izleyici_basliklari,
    )
    assert yanit.status_code == 403


def test_islem_silme_sadece_admin(
    client: TestClient, admin_basliklari, analist_basliklari, hesap_olustur, islem_ekle
) -> None:
    hesap = hesap_olustur()
    birinci = islem_ekle(hesap)
    ikinci = islem_ekle(hesap)
    assert client.delete(
        f"{API}/transactions/{birinci.id}", headers=analist_basliklari
    ).status_code == 403
    assert client.delete(
        f"{API}/transactions/{ikinci.id}", headers=admin_basliklari
    ).status_code == 204


# --- Asenkron toplu yukleme --------------------------------------------------


def test_toplu_yukleme_202_ve_gorev_kimligi_doner(
    client: TestClient, analist_basliklari, hesap_olustur, sahte_kuyruk
) -> None:
    """Istek beklemeden 202 doner; kayitlar worker'da islenir."""
    hesap = hesap_olustur()
    yanit = client.post(
        f"{API}/transactions/bulk",
        json=[_islem(hesap.id), _islem(hesap.id, amount="99.99")],
        headers=analist_basliklari,
    )
    assert yanit.status_code == 202
    govde = yanit.json()
    assert govde["accepted"] == 2
    assert govde["task_id"]
    assert govde["status_url"] == f"{API}/tasks/{govde['task_id']}"
    assert sahte_kuyruk["gorevler"][0][0] == "import_transactions_task"


def test_bos_toplu_yukleme_reddedilir(client: TestClient, analist_basliklari) -> None:
    yanit = client.post(f"{API}/transactions/bulk", json=[], headers=analist_basliklari)
    assert yanit.status_code == 422


def test_izleyici_toplu_yukleme_yapamaz(
    client: TestClient, izleyici_basliklari, hesap_olustur
) -> None:
    hesap = hesap_olustur()
    yanit = client.post(
        f"{API}/transactions/bulk", json=[_islem(hesap.id)], headers=izleyici_basliklari
    )
    assert yanit.status_code == 403


def test_csv_yukleme_kuyruga_alinir(
    client: TestClient,
    analist_basliklari,
    hesap_olustur,
    sahte_kuyruk,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    from app.routers import transactions as transactions_router

    monkeypatch.setattr(transactions_router, "UPLOAD_DIR", tmp_path)
    hesap = hesap_olustur()
    icerik = f"account_id,amount,transaction_type\n{hesap.id},250.00,yatirma\n"

    yanit = client.post(
        f"{API}/transactions/bulk/csv",
        files={"file": ("islemler.csv", icerik, "text/csv")},
        headers=analist_basliklari,
    )
    assert yanit.status_code == 202
    assert yanit.json()["accepted"] == -1
    # Dosya diske alinmis ve worker'a yolu verilmis olmali
    kaydedilen = list(tmp_path.glob("*_islemler.csv"))
    assert len(kaydedilen) == 1
    ad, args, _ = sahte_kuyruk["gorevler"][0]
    assert ad == "import_transactions_csv_task"
    assert args[0] == str(kaydedilen[0])


def test_csv_disi_dosya_reddedilir(
    client: TestClient, analist_basliklari, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    from app.routers import transactions as transactions_router

    monkeypatch.setattr(transactions_router, "UPLOAD_DIR", tmp_path)
    yanit = client.post(
        f"{API}/transactions/bulk/csv",
        files={"file": ("islemler.txt", "veri", "text/plain")},
        headers=analist_basliklari,
    )
    assert yanit.status_code == 400
    assert list(tmp_path.iterdir()) == []


# --- Gorev durumu ------------------------------------------------------------


def test_gorev_durumu_yetki_ister(client: TestClient, izleyici_basliklari) -> None:
    assert client.get(f"{API}/tasks/abc").status_code == 401
    assert client.get(f"{API}/tasks/abc", headers=izleyici_basliklari).status_code == 403


def test_gorev_durumu_okunur(
    client: TestClient, analist_basliklari, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sonuc deposuna gitmeden, durumun oldugu gibi aktarildigi dogrulanir."""
    from app.routers import tasks as tasks_router

    class SahteAsyncResult:
        def __init__(self, task_id: str, app=None) -> None:
            self.state = "SUCCESS"
            self.result = {"total": 2, "created": 2, "failed": 0}

        def ready(self) -> bool:
            return True

    monkeypatch.setattr(tasks_router, "AsyncResult", SahteAsyncResult)
    yanit = client.get(f"{API}/tasks/test-task-1", headers=analist_basliklari)
    assert yanit.status_code == 200
    govde = yanit.json()
    assert govde["state"] == "SUCCESS"
    assert govde["ready"] is True
    assert govde["successful"] is True
    assert govde["result"]["created"] == 2
