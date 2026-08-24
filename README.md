# Banking Fraud Detection System

Banka işlemlerini toplayan, bu işlemleri **eşzamansız** olarak işleyen ve kural
tabanlı bir motorla **sahtecilik uyarıları** üreten REST API.

Teknolojiler: **FastAPI · PostgreSQL · SQLAlchemy 2.0 · Alembic · Celery ·
RabbitMQ · Pydantic v2 / pydantic-settings · JWT · Docker Compose · pytest**

---

## İçindekiler

1. [Özellikler](#özellikler)
2. [Mimari](#mimari)
3. [Kurulum](#kurulum)
4. [Yapılandırma (Pydantic Settings)](#yapılandırma-pydantic-settings)
5. [Celery / RabbitMQ akışı](#celery--rabbitmq-akışı)
6. [Sahtecilik kural motoru](#sahtecilik-kural-motoru)
7. [Kimlik doğrulama ve rol matrisi](#kimlik-doğrulama-ve-rol-matrisi)
8. [Uç nokta listesi](#uç-nokta-listesi)
9. [Örnek akış](#örnek-akış)
10. [Testler](#testler)
11. [Veritabanı göçleri](#veritabanı-göçleri)
12. [Proje yapısı](#proje-yapısı)

---

## Özellikler

- Hesap (Account), işlem (Transaction), sahtecilik uyarısı (FraudAlert) ve
  kullanıcı (User) için tam CRUD ve filtreleme.
- İşlem kaydedilir kaydedilmez sahtecilik analizi **kuyruğa** bırakılır; istek
  kural motorunu beklemez.
- JSON dizisi veya **CSV dosyası** ile toplu yükleme; CSV parçalı okunur, yüz
  binlerce satır belleğe sığar.
- Üç kurallı sahtecilik motoru; biriken uyarılar hesabı **otomatik dondurur**.
- Uyarı oluşunca RabbitMQ topic exchange'ine `fraud.alert.created` **olayı**
  yayımlanır; ilgilenen servisler kendi kuyruğunu bağlayarak dinleyebilir.
- JWT tabanlı kimlik doğrulama ve **4 rollü** yetkilendirme.
- Tip güvenli yapılandırma: eksik ya da hatalı ayar varsa uygulama **açılışta**
  durur.
- 121 test (birim + bütünleşme), ayrı test veritabanıyla.

---

## Mimari

```
                    ┌───────────────────────────────┐
   HTTP (JWT)       │            FastAPI            │
  ────────────────► │   routers → services → ORM    │
                    └───────┬───────────────┬───────┘
                            │               │
              görev yayınla │               │ okuma/yazma
                            ▼               ▼
                    ┌───────────────┐   ┌───────────────┐
                    │   RabbitMQ    │   │  PostgreSQL   │
                    │  (kuyruk +    │   │ (veri + görev │
                    │   olaylar)    │   │  sonuçları)   │
                    └───────┬───────┘   └───────▲───────┘
                            │ görev             │
                            ▼                   │
                    ┌───────────────────────────┴───┐
                    │        Celery işçisi          │
                    │  toplu yükleme + kural motoru │
                    └───────────────────────────────┘
```

**Katmanlar** (`app/` altında):

| Katman | Sorumluluk |
| --- | --- |
| `routers/` | HTTP: doğrulama, yetki, durum kodları. İş mantığı içermez. |
| `services/` | İş kuralları ve veritabanı erişimi. HTTP'den bağımsızdır; aynı kod hem API'de hem işçide çalışır. |
| `models/` | SQLAlchemy 2.0 ORM modelleri (`Mapped[...]` tipli). |
| `schemas/` | Pydantic istek/yanıt şemaları. |
| `tasks/` | Celery uygulaması ve eşzamansız görevler. |
| `core/` | Ayarlar, güvenlik (JWT/bcrypt), bağımlılıklar, olay yayını, alan hataları. |
| `db/` | Engine, oturum (session) ve `Base`. |

Servis katmanı, HTTP'ye ait `HTTPException` yerine alan hataları fırlatır
(`AccountNotFoundError`, `AccountFrozenError`, `TransactionNotFoundError`);
`app/main.py` bunları HTTP durum kodlarına çevirir. Böylece aynı servis kodu
Celery işçisi içinde de anlamlı kalır.

---

## Kurulum

Gereken tek şey **Docker** ve **Docker Compose**.

```bash
git clone https://github.com/<kullanici>/Banking-Fraud-Detection-System.git
cd Banking-Fraud-Detection-System

# 1) Ayar dosyasını oluştur
cp .env.example .env

# 2) .env içindeki zorunlu alanları doldur:
#    POSTGRES_PASSWORD, RABBITMQ_DEFAULT_PASS ve SECRET_KEY
python -c "import secrets; print(secrets.token_urlsafe(48))"   # SECRET_KEY için

# 3) Ayağa kaldır
docker compose up --build
```

Açılan servisler:

| Servis | Adres | Açıklama |
| --- | --- | --- |
| API | http://localhost:8000 | FastAPI (Swagger: `/docs`, ReDoc: `/redoc`) |
| PostgreSQL | `localhost:5432` | Veri + Celery görev sonuçları |
| RabbitMQ | `localhost:5672` | Kuyruk; yönetim arayüzü http://localhost:15672 |
| Celery işçisi | — | Toplu yükleme ve sahtecilik analizi |

API konteyneri açılırken Alembic göçlerini kendisi uygular; elle bir adım
gerekmez.

Sağlık denetimi:

```bash
curl http://localhost:8000/health
# {"status":"ok","service":"Banking Fraud Detection System"}
```

---

## Yapılandırma (Pydantic Settings)

Bütün ayarlar `app/core/config.py` içindeki `Settings(BaseSettings)` sınıfında
**tek bir yerde** ve **tip belirtimiyle** tanımlıdır. Projenin hiçbir yerinde
`os.environ`'a doğrudan erişilmez; her modül `from app.core.config import
settings` der.

Özellikler:

- **Zorunlu alanların varsayılan değeri yoktur.** `SECRET_KEY`,
  `POSTGRES_USER/PASSWORD/DB`, `RABBITMQ_DEFAULT_USER/PASS` eksikse uygulama
  çalışmaya başlamaz; hangi ayarın eksik olduğunu söyleyen bir hata verip durur:

  ```
  ConfigurationError: Uygulama ayarlari okunamadi. Asagidaki ayarlari .env dosyasinda duzeltin:
    - SECRET_KEY: zorunlu ayar eksik
    - POSTGRES_PASSWORD: bos birakilamaz
  (Ornek icin .env.example dosyasina bakin.)
  ```

- **Hassas alanlar `SecretStr` tipindedir.** `SECRET_KEY`, `POSTGRES_PASSWORD`
  ve `RABBITMQ_DEFAULT_PASS` kayıtlara ve `repr` çıktısına `**********` olarak
  düşer; düz değere yalnızca `settings.jwt_secret` gibi açık çağrılarla
  erişilir.
- **Tipler ve sınırlar doğrulanır.** `POSTGRES_PORT: int (1-65535)`,
  `DEBUG: bool`, `CSV_CHUNK_SIZE: int (100-100000)`, `ALGORITHM` yalnızca
  HS256/HS384/HS512 olabilir, `SECRET_KEY` en az 32 karakter olmalı ve
  `.env.example` içindeki örnek değer bırakılmış olamaz.
- **Bağlantı adresleri parçalardan üretilir.** `DATABASE_URL` ve `RABBITMQ_URL`
  verilmezse `POSTGRES_*` / `RABBITMQ_*` alanlarından oluşturulur; parolalar URL
  için kodlanır (`@`, `:`, `/` içeren parolalar adresi bozmaz). Dışarıdaki bir
  veritabanı ya da kuyruk sunucusu kullanılacaksa adres doğrudan verilebilir.
- `.env` dosyası `model_config = SettingsConfigDict(env_file=".env")` ile
  kendiliğinden okunur; ortam değişkenleri `.env` değerlerini ezer (Docker'da
  `POSTGRES_HOST` böyle `postgres` olur).

Bütün ayarlar ve açıklamaları için: **[.env.example](.env.example)**.

> `.env` dosyası `.gitignore` içindedir ve imaja da kopyalanmaz
> (`.dockerignore`); değerler konteynere `env_file` ile geçirilir.

---

## Celery / RabbitMQ akışı

Uzun süren işler isteği bekletmez. Kuyruk RabbitMQ'da, görev sonuçları
PostgreSQL'de tutulur (`db+postgresql://...`); böylece bir görevin durumu
tekrar tekrar sorgulanabilir.

**1. Tek işlem**

```
POST /api/v1/transactions
   └─ servis: hesap var mı / donmuş mu?     → kayıt
   └─ analyze_transaction_task.delay(id)    → RabbitMQ
   └─ 201 Created (istek burada biter)
                                    işçi: kural motoru → uyarılar → otomatik dondurma
                                          └─ fraud.alert.created olayı yayımlanır
```

**2. Toplu yükleme (JSON)**

```
POST /api/v1/transactions/bulk        →  202 Accepted { task_id, status_url }
   └─ import_transactions_task        →  kayıtlar yazılır
        └─ analyze_transactions_task  →  yazılan işlemler çözümlenir
GET  /api/v1/tasks/{task_id}          →  PENDING / STARTED / SUCCESS / FAILURE
```

**3. Toplu yükleme (CSV)**

```
POST /api/v1/transactions/bulk/csv    →  dosya diske alınır (paylaşılan birim)
   └─ import_transactions_csv_task    →  pandas ile CSV_CHUNK_SIZE'lık parçalar
        ├─ her parça yazılır yazılmaz çözümleme görevine gönderilir
        └─ her parçada state="PROGRESS" + işlenen satır sayısı bildirilir
GET  /api/v1/tasks/{task_id}          →  { state: "PROGRESS", result: { total, created, failed } }
```

İşçi ayarları (`app/tasks/celery_app.py`): `task_acks_late=True` ve
`worker_prefetch_multiplier=1` — bir işçi kuyruğu tek başına doldurmaz, görev
işlenmeden onaylanmaz. `task_track_started=True` ile "STARTED" durumu da
raporlanır.

**Olay yayını.** Uyarı veritabanına *yazıldıktan sonra* `fraud_events` adlı
topic exchange'e `fraud.alert.created` yönlendirme anahtarıyla bir olay basılır
ve kalıcı `fraud.alerts` kuyruğuna düşer. Kuyruk sunucusuna ulaşılamazsa olay
kaybedilir ama **işlem/uyarı kaydı geri alınmaz**: olay yayını ana işi
bloklamaz (`app/core/events.py`).

---

## Sahtecilik kural motoru

`app/services/fraud_service.py`. Her işlem üç kuraldan geçer; eşiklerin hepsi
`.env` ile değiştirilebilir.

| # | Kural | Ne zaman uyarı üretir | İlgili ayarlar |
| --- | --- | --- | --- |
| 1 | **Anormal tutar** (`anormal_tutar`) | İşlem tutarı, hesabın geçmiş ortalamasının `FRAUD_AMOUNT_MULTIPLIER` katını aşarsa. Hesabın en az `FRAUD_AMOUNT_MIN_HISTORY` işlemi yoksa kural sessiz kalır (ortalama güvenilir değildir). | `FRAUD_AMOUNT_MULTIPLIER=3.0`, `FRAUD_AMOUNT_MIN_HISTORY=5` |
| 2 | **Hız aşımı** (`hiz_asimi`) | `FRAUD_VELOCITY_WINDOW_MINUTES` dakika içinde `FRAUD_VELOCITY_MAX_COUNT` sayısından fazla işlem yapılırsa. | `FRAUD_VELOCITY_WINDOW_MINUTES=5`, `FRAUD_VELOCITY_MAX_COUNT=5` |
| 3 | **Konum uyuşmazlığı** (`konum_uyusmazligi`) | `FRAUD_LOCATION_WINDOW_MINUTES` dakika içinde farklı konumlardan işlem yapılırsa. | `FRAUD_LOCATION_WINDOW_MINUTES=60` |

**Önem derecesi**: kural eşiğin iki katını da aşıyorsa `kritik`, aksi hâlde
`yuksek` (konum kuralı her zaman `yuksek`). Her uyarı; gözlenen değer, eşik ve
insanın okuyabileceği bir açıklamayla kaydedilir — bir uyarının neden üretildiği
sonradan denetlenebilir.

**Otomatik hesap dondurma**: bir hesapta *açık* (`acik` veya `incelemede`)
duran `yuksek`/`kritik` uyarı sayısı `FRAUD_AUTO_FREEZE_THRESHOLD` değerini
aşarsa hesap `donduruldu` durumuna alınır ve risk seviyesi `yuksek` yapılır.
Donmuş hesap yeni işlem kabul etmez (`409 Conflict`). Uyarılar kapatılınca sayaç
düşer.

---

## Kimlik doğrulama ve rol matrisi

`POST /api/v1/auth/login` bir **JWT** döner; belirtecin içinde kullanıcı
kimliği, kullanıcı adı ve **rol** taşınır. Yetki denetimi belirteçteki rolden
yapılır, her istekte veritabanına ek sorgu atılmaz. Parolalar yalnızca **bcrypt**
özeti (hash) olarak saklanır.

İlk kullanıcı, belirteç olmadan `admin` rolünü seçebilir (sistemin ilk
yöneticisi); sonrasında ayrıcalıklı rol atamak için yönetici yetkisi gerekir.
Rol belirtilmezse en düşük yetkili rol (`viewer`) atanır.

| İşlem | admin | fraud_analyst | compliance_officer | viewer |
| --- | :---: | :---: | :---: | :---: |
| Kayıt / giriş (`/auth/register`, `/auth/login`) | herkese açık | | | |
| Kendi bilgisi (`GET /auth/me`) | ✅ | ✅ | ✅ | ✅ |
| Kullanıcıları listele (`GET /auth/users`) | ✅ | ❌ | ❌ | ❌ |
| Hesap oluştur / sil | ✅ | ❌ | ❌ | ❌ |
| Hesap güncelle (durum/risk) | ✅ | ✅ | ✅ | ❌ |
| Hesapları görüntüle | ✅ | ✅ | ✅ | ✅ |
| İşlem oluştur / durum güncelle | ✅ | ✅ | ❌ | ❌ |
| Toplu yükleme (JSON / CSV) | ✅ | ✅ | ❌ | ❌ |
| İşlem sil | ✅ | ❌ | ❌ | ❌ |
| İşlemleri / uyarıları görüntüle | ✅ | ✅ | ✅ | ✅ |
| Elle çözümleme (`POST /alerts/analyze/{id}`) | ✅ | ✅ | ❌ | ❌ |
| Uyarı durumu güncelle | ✅ | ✅ | ✅ | ❌ |
| Görev durumu sorgula (`GET /tasks/{id}`) | ✅ | ✅ | ❌ | ❌ |

Belirteç yoksa ya da geçersizse **401**, rol yetmiyorsa **403** döner.

---
![Swagger](docs/banking_swagger.png)
## Uç nokta listesi

Taban yol: `/api/v1` (`API_V1_PREFIX` ile değiştirilebilir).

### Kimlik doğrulama

| Metot | Yol | Yetki | Açıklama |
| --- | --- | --- | --- |
| POST | `/auth/register` | açık* | Kullanıcı kaydı (*ayrıcalıklı rol için yönetici) |
| POST | `/auth/login` | açık | JWT üretir (form: `username`, `password`) |
| GET | `/auth/me` | belirteç | Belirteçteki kullanıcı bilgisi |
| GET | `/auth/users` | admin | Kullanıcıları listeler |

### Hesaplar

| Metot | Yol | Yetki | Açıklama |
| --- | --- | --- | --- |
| POST | `/accounts` | admin | Hesap açar (409: numara zaten var) |
| GET | `/accounts` | belirteç | Listeler (`skip`, `limit`, `status`) |
| GET | `/accounts/{id}` | belirteç | Ayrıntı (404) |
| PATCH | `/accounts/{id}` | admin, analyst, compliance | Kısmi güncelleme |
| DELETE | `/accounts/{id}` | admin | Siler (işlem ve uyarıları da silinir) |

### İşlemler

| Metot | Yol | Yetki | Açıklama |
| --- | --- | --- | --- |
| POST | `/transactions` | admin, analyst | İşlemi kaydeder, çözümlemeyi kuyruğa bırakır (404 hesap yok, 409 hesap donmuş) |
| POST | `/transactions/bulk` | admin, analyst | JSON dizisiyle toplu yükleme → **202** |
| POST | `/transactions/bulk/csv` | admin, analyst | CSV yükleme → **202** (400: uzantı .csv değil) |
| GET | `/transactions` | belirteç | Listeler (`account_id`, `type`, `status`, `skip`, `limit`) |
| GET | `/transactions/{id}` | belirteç | Ayrıntı (404) |
| PATCH | `/transactions/{id}` | admin, analyst | Durumu günceller (`onaylandi`/`reddedildi`) |
| DELETE | `/transactions/{id}` | admin | Siler |

### Sahtecilik uyarıları

| Metot | Yol | Yetki | Açıklama |
| --- | --- | --- | --- |
| GET | `/alerts` | belirteç | Listeler (`account_id`, `type`, `severity`, `status`) |
| GET | `/alerts/{id}` | belirteç | Ayrıntı (404) |
| POST | `/alerts/analyze/{transaction_id}` | admin, analyst | İşlemi kural motorundan elle geçirir |
| PATCH | `/alerts/{id}` | admin, analyst, compliance | İnceleme durumunu günceller; kapatan kullanıcı kaydedilir |

### Görevler ve sağlık

| Metot | Yol | Yetki | Açıklama |
| --- | --- | --- | --- |
| GET | `/tasks/{task_id}` | admin, analyst | Eşzamansız görevin durumu ve sonucu |
| GET | `/health` | açık | Servis ayakta mı |
| GET | `/` | açık | Karşılama + belge bağlantısı |

---

## Örnek akış

```bash
BASE=http://localhost:8000/api/v1

# 1) İlk kullanıcı (yönetici) ve giriş
curl -s -X POST $BASE/auth/register -H "Content-Type: application/json" \
  -d '{"username":"emirhan","email":"emirhan@ornek.com","password":"Parola1234","role":"admin"}'

TOKEN=$(curl -s -X POST $BASE/auth/login \
  -d "username=emirhan&password=Parola1234" | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
AUTH="Authorization: Bearer $TOKEN"

# 2) Hesap aç
curl -s -X POST $BASE/accounts -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"account_number":"TR330006100519","owner_name":"Emirhan Uzen","balance":"10000.00"}'

# 3) İşlem gönder (çözümleme kuyruğa girer)
curl -s -X POST $BASE/transactions -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"account_id":1,"amount":"150.00","transaction_type":"yatirma","location":"Istanbul/TR"}'

# 4) Toplu yükleme ve görev takibi
TASK=$(curl -s -X POST $BASE/transactions/bulk -H "$AUTH" -H "Content-Type: application/json" \
  -d '[{"account_id":1,"amount":"90.00","transaction_type":"cekme"}]' \
  | python -c "import sys,json;print(json.load(sys.stdin)['task_id'])")
curl -s $BASE/tasks/$TASK -H "$AUTH"

# 5) Üretilen uyarılar
curl -s "$BASE/alerts?account_id=1" -H "$AUTH"
```

---

## Testler

Testler **ayrı bir veritabanında** çalışır: `TEST_DATABASE_URL` verilmezse
`<POSTGRES_DB>_test` (örneğin `fraud_db_test`) adıyla kendiliğinden oluşturulur.
Uygulama veritabanına dokunulmaz. Her test kendi işlem (transaction) sınırı
içinde çalışır ve sonunda geri alınır; Celery ile RabbitMQ testlerde sahte
sürümleriyle değiştirildiği için kuyruk sunucusu gerekmez.

```bash
docker compose up -d                 # postgres ayakta olmalı
docker compose run --rm api pytest   # 121 test
```

| Dosya | Kapsam |
| --- | --- |
| `tests/test_config.py` | Pydantic Settings: zorunlu alan, tip dönüşümü, SecretStr, adres üretimi |
| `tests/test_security.py` | bcrypt özeti, JWT üretme/çözme, süresi dolmuş ve sahte belirteç |
| `tests/test_auth_api.py` | Kayıt/giriş kuralları, 401/403, ilk yönetici kuralı |
| `tests/test_accounts_api.py` | Hesap CRUD, süzgeçler, rol matrisi, ilişkili kayıtların silinmesi |
| `tests/test_transactions_api.py` | İşlem CRUD, donmuş hesap (409), toplu yükleme (202), CSV, görev durumu |
| `tests/test_alerts_api.py` | Uyarı listeleme/süzme, elle çözümleme, uyarı kapatma |
| `tests/test_fraud_rules.py` | Üç kural, eşik sınırları, olay yayını, otomatik dondurma |
| `tests/test_bulk_import.py` | JSON/CSV toplu yükleme, parçalı okuma, hata raporlama |

---

## Veritabanı göçleri

Şemayı Alembic yönetir; API konteyneri açılırken `alembic upgrade head`
kendiliğinden çalışır.

```bash
docker compose exec api alembic current                    # geçerli sürüm
docker compose exec api alembic history                    # göç geçmişi
docker compose exec api alembic revision --autogenerate -m "aciklama"
docker compose exec api alembic downgrade -1
```

---

## Proje yapısı

```
.
├── alembic/                  # Göç dosyaları (accounts, transactions, fraud_alerts, users)
├── app/
│   ├── core/                 # config (Pydantic Settings), security, dependencies, events, exceptions
│   ├── db/                   # engine, oturum, Base
│   ├── models/               # ORM modelleri ve Enum'lar
│   ├── routers/              # auth, accounts, transactions, alerts, tasks
│   ├── schemas/              # Pydantic şemaları
│   ├── services/             # iş mantığı: account, transaction, user, fraud, bulk_import
│   ├── tasks/                # celery_app, transaction_tasks, fraud_tasks
│   └── main.py               # FastAPI uygulaması ve hata dönüştürücüler
├── tests/                    # pytest: birim + bütünleşme
├── uploads/                  # CSV yüklemeleri (api yazar, işçi okur)
├── docker-compose.yml        # api, celery_worker, postgres, rabbitmq
├── Dockerfile
├── entrypoint.sh             # göç + uvicorn
├── .env.example              # ayar şablonu (.env git'e girmez)
└── requirements.txt
```
