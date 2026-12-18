# See Status (prototip)

Web ajansları için haftalık site raporu fikrinin yapılabilirlik ve fayda testi.
Prod sürümü değil: panel, auth, Postgres, kuyruk, mail ve PDF prototip bitene kadar kapsam dışı.

| Dosya | İçerik |
|---|---|
| [sprint.md](sprint.md) | **Aktif plan ve ilerleme.** Her push'tan önce güncellenir |
| [progress.md](progress.md) | Karar günlüğü (K-xx), açık kararlar, riskler |
| [docs/See Status.md](docs/See%20Status.md) | En güncel ürün dökümanı |
| [docs/urun-dokumani.md](docs/urun-dokumani.md) | İş modeli, aktörler, değişmez kurallar |
| [docs/teknik-spec.md](docs/teknik-spec.md) | Veri modeli, tarama motoru, kontrol katalogu |
| [docs/sprint-plan.md](docs/sprint-plan.md) | Prod planı (S0-S9), prototip "devam" çıkarsa |
| [config/checks.yml](config/checks.yml) | Kontrol katalogu, koda gömülmez |

## Kurulum

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
```

## Kullanım

```powershell
# Tek site
.venv\Scripts\seestatus scan ornek-site.com.tr

# Dosyadaki tüm siteler (her satırda bir site, # yorum)
.venv\Scripts\seestatus batch examples\sites.txt

# Son taramalar
.venv\Scripts\seestatus scans
```

Seçenekler: `--max-pages 200`, `--delay-ms 1000`, `--db data\seestatus.db`.

Sonuçlar `data/seestatus.db` (SQLite) içine yazılır. Klasör git'e girmez.
Şema değişirse dosyayı silip yeniden oluşturmak yeterli; prototipte migration yok.

## Tarama kuralları

- Site başına sıralı istek, istekler arası en az 1 sn (robots.txt `Crawl-delay` daha uzunsa o)
- Aynı anda en fazla 3 site
- robots.txt'e uyulur; ana sayfa her durumda bir kez çekilir
- 429/503'te exponential backoff, 3 denemeden sonra tarama `partial`
- WAF/bot koruması (Cloudflare challenge vb.) bulgu değil, `blocker` olarak kaydedilir

## Test

```powershell
.venv\Scripts\python -m pytest
.venv\Scripts\ruff check .
```
