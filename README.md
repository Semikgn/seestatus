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
# Tek site: tarar, kontrolleri çalıştırır, data\out\ altına HTML yazar
.venv\Scripts\seestatus scan ornek-site.com.tr

# Dosyadaki tüm siteler (her satırda bir site, # yorum)
.venv\Scripts\seestatus batch examples\sites.txt

# Bir sitenin bulgu sayfasını tarayıcıda aç
.venv\Scripts\seestatus show ornek-site.com.tr

# Tüm siteler için genel bakış (data\out\index.html)
.venv\Scripts\seestatus report --open

# Onay bekleyen bulguların retry'larını koş (zamanı gelenler; --force hepsi)
.venv\Scripts\seestatus recheck

# Son taramalar ve JSON dışa aktarma
.venv\Scripts\seestatus scans
.venv\Scripts\seestatus export ornek-site.com.tr --out bulgular.json
```

Seçenekler: `--max-pages 200`, `--delay-ms 1000`, `--db data\seestatus.db`, `--out data\out`,
`--no-checks` (sadece tara).

Sonuçlar `data/seestatus.db` (SQLite) içine, HTML'ler `data/out/` altına yazılır. Klasör git'e girmez.
Şema değişirse dosyayı silip yeniden oluşturmak yeterli; prototipte migration yok.

### Bulgular nasıl işlenir

- Her kontrol her taramada bir kontrol kaydı yazar (geçti / sorun / atlandı / hata).
- Yanlış pozitif riski yüksek kontroller önce **onay bekliyor** durumunda başlar; `config/checks.yml`
  içindeki `confirm_scans` kadar taramada görülünce panele düşer. Arada `recheck` ile hedefli tekrar
  kontrol yapılır; düzelen aday elenir.
- Panele düşen bulgular kovalara ayrılır: **Şimdi** (kritikler + en önemli işler, en fazla 8 iş),
  **Sırada**, **Arşiv** (düşük öncelik), **Bilgi** (ajansın kontrolünde olmayan, örn. kırık dış link).
- Taramada kaybolan bulgu "kendiliğinden düzeldi" olur; geri gelirse yeniden açılır.
- WAF/bot koruması olan sitede hiçbir kontrol bulgu üretmez; site "taranamadı" olarak işaretlenir.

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
