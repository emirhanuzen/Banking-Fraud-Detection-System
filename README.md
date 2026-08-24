# Banking Fraud Detection System

Banka islemlerini toplayan, bu islemleri **asenkron** olarak isleyen ve kural
tabanli bir motorla **sahtecilik uyarilari** ureten REST API.

Teknolojiler: **FastAPI · PostgreSQL · SQLAlchemy 2.0 · Alembic · Celery ·
RabbitMQ · Pydantic v2 / pydantic-settings · JWT · Docker Compose · pytest**

---

## Icindekiler

1. [Ozellikler](#ozellikler)
2. [Mimari](#mimari)
3. [Kurulum](#kurulum)
4. [Yapilandirma (Pydantic Settings)](#yapilandirma-pydantic-settings)
5. [Celery / RabbitMQ akisi](#celery--rabbitmq-akisi)
6. [Sahtecilik kural motoru](#sahtecilik-kural-motoru)
7. [Kimlik dogrulama ve rol matrisi](#kimlik-dogrulama-ve-rol-matrisi)
8. [Endpoint listesi](#endpoint-listesi)
9. [Ornek akis](#ornek-akis)
10. [Testler](#testler)
11. [Veritabani gocleri](#veritabani-gocleri)
12. [Proje yapisi](#proje-yapisi)

---

## Ozellikler

- Hesap (Account), islem (Transaction), sahtecilik uyarisi (FraudAlert) ve
  kullanici (User) icin tam CRUD ve filtreleme.
- Islem kaydedilir kaydedilmez sahtecilik analizi **kuyruga** birakilir; istek
  kural motorunu beklemez.
- JSON dizisi veya **CSV dosyasi** ile toplu yukleme; CSV parcali (chunk)
  okunur, yuz binlerce satir bellege sigar.
- Uc kurallik sahtecilik motoru; biriken uyarilar hesabi **otomatik dondurur**.
- Uyari olusunca RabbitMQ topic exchange'ine `fraud.alert.created` **olayi**
  yayinlanir; ilgilenen servisler kendi kuyrugunu baglayarak dinleyebilir.
- JWT tabanli kimlik dogrulama ve **4 rollu** yetkilendirme.
- Tip guvenli yapilandirma: eksik/yanlis ayar varsa uygulama **acilista** durur.
- 121 test (birim + entegrasyon), ayri test veritabaniyla.

---

## Mimari

```
                    ┌───────────────────────────────┐
   HTTP (JWT)       │            FastAPI            │
  ────────────────► │   routers → services → ORM    │
                    └───────┬───────────────┬───────┘
                            │               │
              gorev yayinla │               │ okuma/yazma
                            ▼               ▼
                    ┌───────────────┐   ┌───────────────┐
                    │   RabbitMQ    │   │  PostgreSQL   │
                    │  (broker +    │   │ (veri + gorev │
                    │   olaylar)    │   │   sonuclari)  │
                    └───────┬───────┘   └───────▲───────┘
                            │ gorev             │
                            ▼                   │
                    ┌───────────────────────────┴───┐
                    │        Celery worker          │
                    │  toplu yukleme + kural motoru │
                    └───────────────────────────────┘
```

**Katmanlar** (`app/` altinda):

| Katman | Sorumluluk |
| --- | --- |
| `routers/` | HTTP: dogrulama, yetki, durum kodlari. Is mantigi icermez. |
| `services/` | Is kurallari ve veritabani erisimi. HTTP'den bagimsizdir; ayni kod hem API'de hem worker'da calisir. |
| `models/` | SQLAlchemy 2.0 ORM modelleri (`Mapped[...]` tipli). |
| `schemas/` | Pydantic istek/yanit semalari. |
| `tasks/` | Celery uygulamasi ve asenkron gorevler. |
| `core/` | Ayarlar, guvenlik (JWT/bcrypt), bagimliliklar, olay yayini, alan hatalari. |
| `db/` | Engine, session ve `Base`. |

Servis katmani HTTP'ye ait `HTTPException` yerine alan hatalari firlatir
(`AccountNotFoundError`, `AccountFrozenError`, `TransactionNotFoundError`);
`app/main.py` bunlari HTTP durum kodlarina cevirir. Boylece ayni servis kodu
Celery worker'i icinde de anlamli kalir.

---

## Kurulum

Gereken tek sey **Docker** ve **Docker Compose**.

```bash
git clone https://github.com/<kullanici>/Banking-Fraud-Detection-System.git
cd Banking-Fraud-Detection-System

# 1) Ayar dosyasini olustur
cp .env.example .env

# 2) .env icindeki zorunlu alanlari doldur:
#    POSTGRES_PASSWORD, RABBITMQ_DEFAULT_PASS ve SECRET_KEY
python -c "import secrets; print(secrets.token_urlsafe(48))"   # SECRET_KEY icin

# 3) Ayaga kaldir
docker compose up --build
```

Acilan servisler:

| Servis | Adres | Aciklama |
| --- | --- | --- |
| API | http://localhost:8000 | FastAPI (Swagger: `/docs`, ReDoc: `/redoc`) |
| PostgreSQL | `localhost:5432` | Veri + Celery gorev sonuclari |
| RabbitMQ | `localhost:5672` | Broker; yonetim arayuzu http://localhost:15672 |
| Celery worker | — | Toplu yukleme ve sahtecilik analizi |

API konteyneri acilirken Alembic goclerini kendisi uygular; elle bir adim
gerekmez.

Saglik kontrolu:

```bash
curl http://localhost:8000/health
# {"status":"ok","service":"Banking Fraud Detection System"}
```

---

## Yapilandirma (Pydantic Settings)

Butun ayarlar `app/core/config.py` icindeki `Settings(BaseSettings)` sinifinda
**tek bir yerde** ve **tip belirtimiyle** tanimlidir. Projenin hicbir yerinde
`os.environ`'a dogrudan erisilmez; her modul `from app.core.config import
settings` der.

Ozellikler:

- **Zorunlu alanlarin varsayilan degeri yoktur.** `SECRET_KEY`,
  `POSTGRES_USER/PASSWORD/DB`, `RABBITMQ_DEFAULT_USER/PASS` eksikse uygulama
  calismaya baslamaz; hangi ayarin eksik oldugunu soyleyen bir hata verip durur:

  ```
  ConfigurationError: Uygulama ayarlari okunamadi. Asagidaki ayarlari .env dosyasinda duzeltin:
    - SECRET_KEY: zorunlu ayar eksik
    - POSTGRES_PASSWORD: bos birakilamaz
  (Ornek icin .env.example dosyasina bakin.)
  ```

- **Hassas alanlar `SecretStr`.** `SECRET_KEY`, `POSTGRES_PASSWORD` ve
  `RABBITMQ_DEFAULT_PASS` loglara/`repr` ciktisina `**********` olarak duser;
  duz degere yalnizca `settings.jwt_secret` gibi acik cagrilarla erisilir.
- **Tipler ve sinirlar dogrulanir.** `POSTGRES_PORT: int (1-65535)`,
  `DEBUG: bool`, `CSV_CHUNK_SIZE: int (100-100000)`, `ALGORITHM` yalnizca
  HS256/HS384/HS512 olabilir, `SECRET_KEY` en az 32 karakter olmali ve
  `.env.example` icindeki ornek deger birakilmis olamaz.
- **Baglanti adresleri parcalardan uretilir.** `DATABASE_URL` ve `RABBITMQ_URL`
  verilmezse `POSTGRES_*` / `RABBITMQ_*` alanlarindan olusturulur; parolalar URL
  icin kodlanir (`@`, `:`, `/` iceren parolalar adresi bozmaz). Harici bir
  veritabani/broker kullanilacaksa adres dogrudan verilebilir.
- `.env` dosyasi `model_config = SettingsConfigDict(env_file=".env")` ile
  otomatik okunur; ortam degiskenleri `.env` degerlerini ezer (Docker'da
  `POSTGRES_HOST` boyle `postgres` olur).

Butun ayarlar ve aciklamalari icin: **[.env.example](.env.example)**.

> `.env` dosyasi `.gitignore` icindedir ve imaja da kopyalanmaz
> (`.dockerignore`); degerler konteynere `env_file` ile gecirilir.

---

## Celery / RabbitMQ akisi

Uzun suren isler istegi bekletmez. Kuyruk RabbitMQ, gorev sonuclari
PostgreSQL'de tutulur (`db+postgresql://...`), boylece bir gorevin durumu
tekrar tekrar sorgulanabilir.

**1. Tek islem**

```
POST /api/v1/transactions
   └─ service: hesap var mi / donmus mu?  → kayit
   └─ analyze_transaction_task.delay(id)  → RabbitMQ
   └─ 201 Created (istek burada biter)
                                    worker: kural motoru → uyarilar → otomatik dondurma
                                            └─ fraud.alert.created olayi yayinlanir
```

**2. Toplu yukleme (JSON)**

```
POST /api/v1/transactions/bulk        →  202 Accepted { task_id, status_url }
   └─ import_transactions_task        →  kayitlar yazilir
        └─ analyze_transactions_task  →  yazilan islemler analiz edilir
GET  /api/v1/tasks/{task_id}          →  PENDING / STARTED / SUCCESS / FAILURE
```

**3. Toplu yukleme (CSV)**

```
POST /api/v1/transactions/bulk/csv    →  dosya diske alinir (paylasilan volume)
   └─ import_transactions_csv_task    →  pandas ile CSV_CHUNK_SIZE'lik parcalar
        ├─ her parca yazilir yazilmaz analiz gorevine gonderilir
        └─ her parcada state="PROGRESS" + islenen satir sayisi bildirilir
GET  /api/v1/tasks/{task_id}          →  { state: "PROGRESS", result: { total, created, failed } }
```

Worker ayarlari (`app/tasks/celery_app.py`): `task_acks_late=True` ve
`worker_prefetch_multiplier=1` — bir worker kuyrugu tek basina doldurmaz, gorev
islenmeden onaylanmaz. `task_track_started=True` ile "STARTED" durumu da
raporlanir.

**Olay yayini.** Uyari veritabanina *yazildiktan sonra* `fraud_events` adli
topic exchange'e `fraud.alert.created` yonlendirme anahtariyla bir olay basilir
ve kalici `fraud.alerts` kuyruguna dusler. Broker'a ulasilamazsa olay
kaybedilir ama **islem/uyari kaydi geri alinmaz**: olay yayini ana isi
bloklamaz (`app/core/events.py`).

---

## Sahtecilik kural motoru

`app/services/fraud_service.py`. Her islem uc kuraldan gecer; esiklerin hepsi
`.env` ile degistirilebilir.

| # | Kural | Ne zaman uyari uretir | Ilgili ayarlar |
| --- | --- | --- | --- |
| 1 | **Anormal tutar** (`anormal_tutar`) | Islem tutari, hesabin gecmis ortalamasinin `FRAUD_AMOUNT_MULTIPLIER` katini asarsa. Hesabin en az `FRAUD_AMOUNT_MIN_HISTORY` islemi yoksa kural sessiz kalir (ortalama guvenilir degildir). | `FRAUD_AMOUNT_MULTIPLIER=3.0`, `FRAUD_AMOUNT_MIN_HISTORY=5` |
| 2 | **Hiz asimi** (`hiz_asimi`) | `FRAUD_VELOCITY_WINDOW_MINUTES` dakika icinde `FRAUD_VELOCITY_MAX_COUNT`'tan fazla islem yapilirsa. | `FRAUD_VELOCITY_WINDOW_MINUTES=5`, `FRAUD_VELOCITY_MAX_COUNT=5` |
| 3 | **Konum uyusmazligi** (`konum_uyusmazligi`) | `FRAUD_LOCATION_WINDOW_MINUTES` dakika icinde farkli konumlardan islem yapilirsa. | `FRAUD_LOCATION_WINDOW_MINUTES=60` |

**Onem derecesi**: kural esigin iki katini da asiyorsa `kritik`, aksi halde
`yuksek` (konum kurali her zaman `yuksek`). Her uyari; gozlenen deger, esik ve
insan okuyabilir bir aciklama ile kaydedilir — bir uyarinin neden uretildigi
sonradan denetlenebilir.

**Otomatik hesap dondurma**: bir hesapta *acik* (`acik` veya `incelemede`)
duran `yuksek`/`kritik` uyari sayisi `FRAUD_AUTO_FREEZE_THRESHOLD` degerini
asarsa hesap `donduruldu` durumuna alinir ve risk seviyesi `yuksek` yapilir.
Donmus hesap yeni islem kabul etmez (`409 Conflict`). Uyarilar kapatilinca
sayac duser.

---

## Kimlik dogrulama ve rol matrisi

`POST /api/v1/auth/login` bir **JWT** doner; token'da kullanici kimligi,
kullanici adi ve **rol** tasinir. Yetki kontrolu token'daki rolden yapilir,
her istekte veritabanina ekstra sorgu atilmaz. Sifreler yalnizca **bcrypt**
hash'i olarak saklanir.

Ilk kullanici token'siz `admin` rolunu secebilir (sistemin ilk yoneticisi);
sonrasinda ayricalikli rol atamak icin admin yetkisi gerekir. Rol
belirtilmezse en dusuk yetkili rol (`viewer`) atanir.

| Islem | admin | fraud_analyst | compliance_officer | viewer |
| --- | :---: | :---: | :---: | :---: |
| Kayit / giris (`/auth/register`, `/auth/login`) | herkese acik | | | |
| Kendi bilgisi (`GET /auth/me`) | ✅ | ✅ | ✅ | ✅ |
| Kullanicilari listele (`GET /auth/users`) | ✅ | ❌ | ❌ | ❌ |
| Hesap olustur / sil | ✅ | ❌ | ❌ | ❌ |
| Hesap guncelle (durum/risk) | ✅ | ✅ | ✅ | ❌ |
| Hesaplari goruntule | ✅ | ✅ | ✅ | ✅ |
| Islem olustur / durum guncelle | ✅ | ✅ | ❌ | ❌ |
| Toplu yukleme (JSON / CSV) | ✅ | ✅ | ❌ | ❌ |
| Islem sil | ✅ | ❌ | ❌ | ❌ |
| Islemleri / uyarilari goruntule | ✅ | ✅ | ✅ | ✅ |
| Elle analiz (`POST /alerts/analyze/{id}`) | ✅ | ✅ | ❌ | ❌ |
| Uyari durumu guncelle | ✅ | ✅ | ✅ | ❌ |
| Gorev durumu sorgula (`GET /tasks/{id}`) | ✅ | ✅ | ❌ | ❌ |

Token yoksa/gecersizse **401**, rol yetmiyorsa **403** doner.

---

## Endpoint listesi

Taban yol: `/api/v1` (`API_V1_PREFIX` ile degistirilebilir).

### Kimlik dogrulama

| Metot | Yol | Yetki | Aciklama |
| --- | --- | --- | --- |
| POST | `/auth/register` | acik* | Kullanici kaydi (*ayricalikli rol icin admin) |
| POST | `/auth/login` | acik | JWT uretir (form: `username`, `password`) |
| GET | `/auth/me` | token | Token'daki kullanici bilgisi |
| GET | `/auth/users` | admin | Kullanicilari listeler |

### Hesaplar

| Metot | Yol | Yetki | Aciklama |
| --- | --- | --- | --- |
| POST | `/accounts` | admin | Hesap acar (409: numara zaten var) |
| GET | `/accounts` | token | Listeler (`skip`, `limit`, `status`) |
| GET | `/accounts/{id}` | token | Detay (404) |
| PATCH | `/accounts/{id}` | admin, analyst, compliance | Kismi guncelleme |
| DELETE | `/accounts/{id}` | admin | Siler (islem/uyarilari da silinir) |

### Islemler

| Metot | Yol | Yetki | Aciklama |
| --- | --- | --- | --- |
| POST | `/transactions` | admin, analyst | Islem kaydeder, analizi kuyruga birakir (404 hesap yok, 409 hesap donmus) |
| POST | `/transactions/bulk` | admin, analyst | JSON dizisi ile toplu yukleme → **202** |
| POST | `/transactions/bulk/csv` | admin, analyst | CSV yukleme → **202** (400: uzanti .csv degil) |
| GET | `/transactions` | token | Listeler (`account_id`, `type`, `status`, `skip`, `limit`) |
| GET | `/transactions/{id}` | token | Detay (404) |
| PATCH | `/transactions/{id}` | admin, analyst | Durum gunceller (`onaylandi`/`reddedildi`) |
| DELETE | `/transactions/{id}` | admin | Siler |

### Sahtecilik uyarilari

| Metot | Yol | Yetki | Aciklama |
| --- | --- | --- | --- |
| GET | `/alerts` | token | Listeler (`account_id`, `type`, `severity`, `status`) |
| GET | `/alerts/{id}` | token | Detay (404) |
| POST | `/alerts/analyze/{transaction_id}` | admin, analyst | Islemi kural motorundan elle gecirir |
| PATCH | `/alerts/{id}` | admin, analyst, compliance | Inceleme durumunu gunceller; kapatan kullanici kaydedilir |

### Gorevler ve saglik

| Metot | Yol | Yetki | Aciklama |
| --- | --- | --- | --- |
| GET | `/tasks/{task_id}` | admin, analyst | Asenkron gorevin durumu/sonucu |
| GET | `/health` | acik | Servis ayakta mi |
| GET | `/` | acik | Karsilama + dokuman baglantisi |

---

## Ornek akis

```bash
BASE=http://localhost:8000/api/v1

# 1) Ilk kullanici (admin) ve giris
curl -s -X POST $BASE/auth/register -H "Content-Type: application/json" \
  -d '{"username":"emirhan","email":"emirhan@ornek.com","password":"Parola1234","role":"admin"}'

TOKEN=$(curl -s -X POST $BASE/auth/login \
  -d "username=emirhan&password=Parola1234" | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
AUTH="Authorization: Bearer $TOKEN"

# 2) Hesap ac
curl -s -X POST $BASE/accounts -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"account_number":"TR330006100519","owner_name":"Emirhan Uzen","balance":"10000.00"}'

# 3) Islem gonder (analiz kuyruga girer)
curl -s -X POST $BASE/transactions -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"account_id":1,"amount":"150.00","transaction_type":"yatirma","location":"Istanbul/TR"}'

# 4) Toplu yukleme ve gorev takibi
TASK=$(curl -s -X POST $BASE/transactions/bulk -H "$AUTH" -H "Content-Type: application/json" \
  -d '[{"account_id":1,"amount":"90.00","transaction_type":"cekme"}]' \
  | python -c "import sys,json;print(json.load(sys.stdin)['task_id'])")
curl -s $BASE/tasks/$TASK -H "$AUTH"

# 5) Uretilen uyarilar
curl -s "$BASE/alerts?account_id=1" -H "$AUTH"
```

---

## Testler

Testler **ayri bir veritabaninda** calisir: `TEST_DATABASE_URL` verilmezse
`<POSTGRES_DB>_test` (ornegin `fraud_db_test`) adiyla otomatik olusturulur.
Uygulama veritabanina dokunulmaz. Her test kendi transaction'i icinde calisir
ve sonunda geri alinir; Celery ve RabbitMQ testlerde sahte (stub) surumleriyle
degistirildigi icin broker gerekmez.

```bash
docker compose up -d                 # postgres ayakta olmali
docker compose run --rm api pytest   # 121 test
```

| Dosya | Kapsam |
| --- | --- |
| `tests/test_config.py` | Pydantic Settings: zorunlu alan, tip donusumu, SecretStr, URL uretimi |
| `tests/test_security.py` | bcrypt hash, JWT uretme/cozme, suresi dolmus ve sahte token |
| `tests/test_auth_api.py` | Kayit/giris kurallari, 401/403, ilk-admin kurali |
| `tests/test_accounts_api.py` | Hesap CRUD, filtreler, rol matrisi, cascade silme |
| `tests/test_transactions_api.py` | Islem CRUD, donmus hesap (409), toplu yukleme (202), CSV, gorev durumu |
| `tests/test_alerts_api.py` | Uyari listeleme/filtreleme, elle analiz, uyari kapatma |
| `tests/test_fraud_rules.py` | Uc kural, esik sinirlari, olay yayini, otomatik dondurma |
| `tests/test_bulk_import.py` | JSON/CSV toplu yukleme, parcali okuma, hata raporlama |

---

## Veritabani gocleri

Semayi Alembic yonetir; API konteyneri acilirken `alembic upgrade head`
kendiliginden calisir.

```bash
docker compose exec api alembic current                    # mevcut surum
docker compose exec api alembic history                    # goc gecmisi
docker compose exec api alembic revision --autogenerate -m "aciklama"
docker compose exec api alembic downgrade -1
```

---

## Proje yapisi

```
.
├── alembic/                  # Goc dosyalari (accounts, transactions, fraud_alerts, users)
├── app/
│   ├── core/                 # config (Pydantic Settings), security, dependencies, events, exceptions
│   ├── db/                   # engine, session, Base
│   ├── models/               # ORM modelleri ve Enum'lar
│   ├── routers/              # auth, accounts, transactions, alerts, tasks
│   ├── schemas/              # Pydantic semalari
│   ├── services/             # is mantigi: account, transaction, user, fraud, bulk_import
│   ├── tasks/                # celery_app, transaction_tasks, fraud_tasks
│   └── main.py               # FastAPI uygulamasi ve hata donusturucular
├── tests/                    # pytest: birim + entegrasyon
├── uploads/                  # CSV yuklemeleri (api yazar, worker okur)
├── docker-compose.yml        # api, celery_worker, postgres, rabbitmq
├── Dockerfile
├── entrypoint.sh             # migration + uvicorn
├── .env.example              # ayar sablonu (.env git'e girmez)
└── requirements.txt
```
