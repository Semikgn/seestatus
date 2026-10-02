# SeeStatus

Butik web ajanslarına satılan, white-label site bakım ve raporlama servisi. Ajansın müşteri sitelerini periyodik tarar, bulguları ajansın paneline iş listesi olarak düşürür, ajans işi yapınca doğrular ve doğrulanmış kapanışlardan ajansın markasıyla aylık PDF rapor üretip site sahibine gönderir.

Durum: geliştirme başlamadı, iskelet kuruldu.

## Dokümanlar

| Dosya | İçerik |
|---|---|
| [docs/urun-dokumani.md](docs/urun-dokumani.md) | İş modeli, aktörler, değişmez kurallar, marka, reddedilen fikirler |
| [docs/teknik-spec.md](docs/teknik-spec.md) | Veri modeli, tarama motoru, kontrol katalogu, rapor hattı, test kriterleri |
| [docs/sprint-plan.md](docs/sprint-plan.md) | Spec'in sprintlere bölünmüş hali, bitiş kriterleri, saat tahminleri |
| [progress.md](progress.md) | Canlı ilerleme takibi, karar günlüğü, açık kararlar |

Spec ile sprint planı çeliştiğinde spec kazanır. Spec'te düzeltilmesi gereken bir şey bulunduğunda `progress.md` içindeki karar günlüğüne yazılır ve spec güncellenir.

## Teknoloji

Python 3.12, `httpx`, `selectolax`, `arq` + Redis, PostgreSQL 16, SQLAlchemy 2.x async, Alembic, FastAPI, Jinja2, WeasyPrint.

JS render, Lighthouse skorları ve Core Web Vitals bu yığında yapılamaz. Bu kontroller kataloga eklenmez.

## Kurulum

```bash
# Veritabanı ve kuyruk
docker compose up -d

# Python ortamı
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate        # macOS, Linux
pip install -e ".[dev]"

# Ortam değişkenleri
cp .env.example .env

# Testler
pytest
ruff check .
```

WeasyPrint Windows'ta GTK kütüphanelerine ihtiyaç duyuyor. Rapor üretimi (Sprint 7) konteyner içinde çalıştırılacak, yerel kuruluma bağlanmayacak.

## Klasör yapısı

```
config/           kontrol katalogu ve tarama politikaları (koda gömülmez)
docs/             ürün ve teknik dokümanlar, sprint planı
src/seestatus/
  api/            FastAPI uygulaması ve router'lar
  detectors/      kontrol başına bir detector
  models/         SQLAlchemy modelleri
  reports/        Jinja şablonları, PDF üretimi, kontrast
  scanner/        keşif, fetch, politeness, tarama orkestrasyonu
  worker/         arq görevleri ve cron tanımları
tests/
```

## Değişmez kurallar

Kod bu yedi kuralı ihlal edemez. Her biri için test var (bkz. teknik spec §18).

1. Açık bulgu PDF rapora giremez.
2. Ajans beyanı tek başına kapanış değildir, hedefli tarama doğrulamadan rapora yazılmaz.
3. Rapor onayı engelleyici değildir, pencere dolunca otomatik gönderilir.
4. Baseline taraması bulgu üretmez.
5. Yanlış pozitif filtresinden geçmeyen bulgu panele düşmez.
6. Kritik bulgular öncelik kuyruğuna girmez.
7. Üretilen PDF'in hiçbir yerinde SeeStatus geçmez.
