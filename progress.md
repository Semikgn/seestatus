# İlerleme

> **18 Aralık 2026:** Proje önce prototip olarak yapılıyor (yapılabilirlik ve fayda testi). Aktif plan ve ilerleme [`sprint.md`](sprint.md) dosyasında. Bu dosya şimdilik karar günlüğü, açık kararlar ve riskler için tutuluyor; aşağıdaki S0-S9 durum tablosu prod planına ait ve prototip bitene kadar güncellenmiyor.

Son güncelleme: 2 Ekim 2026 (altyapı kararı eklendi)
Aktif sprint: S1 (başlamadı, 5 Ekim'de başlıyor)
Tamamlanan: S0

Kapsam ve bitiş kriterleri `docs/sprint-plan.md` dosyasında. Burası sadece durum tutuyor.

**Nasıl güncellenir:** Bir iş bittiğinde kutusu işaretlenir. Sprint bittiğinde durum tablosundaki satır güncellenir ve bitiş kriterinin karşılandığı yazılır. Spec'ten sapan bir karar alınırsa karar günlüğüne yeni satır eklenir ve `docs/teknik-spec.md` aynı gün güncellenir. Üstteki üç satır her oturumun sonunda güncellenir.

## Durum

| Sprint | Kapsam | Durum | İlerleme | Bitiş kriteri |
|---|---|---|---|---|
| S0 | İskelet ve konfigürasyon | tamamlandı | 5/5 | karşılandı (2 Ekim) |
| S1 | Veri modeli ve tarama çekirdeği | başlamadı | 0/10 | |
| S2 | Detector arayüzü ve kontroller | başlamadı | 0/10 | |
| S3 | Bulgu yaşam döngüsü | başlamadı | 0/10 | |
| S4 | API ve kiracı izolasyonu | başlamadı | 0/8 | |
| S5 | Panel | başlamadı | 0/7 | |
| S6 | Doğrulama ve atıf | başlamadı | 0/6 | |
| S7 | Rapor üretimi | başlamadı | 0/10 | |
| S8 | Mail ve aylık döngü | başlamadı | 0/11 | |
| S9 | Modüller ve olgunlaşma | başlamadı | 0/8 | |

Durum değerleri: başlamadı, sürüyor, bitti ama kriter karşılanmadı, tamamlandı, durdu.

---

## S0 — İskelet ve konfigürasyon

- [x] S0-1 Repo, `.gitignore`, README, CI (ruff + pytest)
- [x] S0-2 `pyproject.toml`, bağımlılıklar, Docker compose (Postgres 16, Redis 7)
- [x] S0-3 Ayarlar katmanı, ortam değişkenleri örneği
- [x] S0-4 Kontrol katalogu ve tarama politikaları YAML olarak
- [x] S0-5 Katalog yükleyici ve doğrulama testleri

12 test geçiyor, lint temiz. Katalogdaki 34 kontrolün 4'ü incelemede değişti (K-04, K-05, K-06).

## S1 — Veri modeli ve tarama çekirdeği

- [ ] S1-1 Modeller: `agencies`, `sites`, `scans`, `pages`, `check_runs`
- [ ] S1-2 Spec'te eksik tablolar: `users`, `email_events`, `site_config` (K-11)
- [ ] S1-3 Alembic kurulumu ve ilk migration
- [ ] S1-4 `httpx` fetcher: HTTP/2, manuel yönlendirme, timeout, hata sınıflandırma
- [ ] S1-5 Keşif: robots.txt, sitemap, BFS depth 3, origin kilidi, URL normalizasyonu
- [ ] S1-6 Politeness: site başına 1 istek/sn, global 3 site, 429/503 backoff
- [ ] S1-7 Tarama orkestrasyonu: `scans` kaydı, `partial` ve `failed`, sayfa kaydetme
- [ ] S1-8 arq worker ve `scan_site` görevi
- [ ] S1-9 Testler: keşif fixture'ları, normalizasyon, politeness zamanlaması
- [ ] S1-10 `pages` saklama politikası: ham kayıt 8 hafta, karşılaştırma için özet tablo (K-14)

## S2 — Detector arayüzü ve kontroller

- [ ] S2-1 `Detector` protokolü, `ScanContext`, `CheckResult`
- [ ] S2-2 Detector kayıt mekanizması, katalog eşleşmesi
- [ ] S2-3 Kritik kontroller (5 kontrol)
- [ ] S2-4 Orta kontroller, HTML tarafı (6 kontrol)
- [ ] S2-5 Orta kontroller, ağ tarafı (6 kontrol)
- [ ] S2-6 `heavy_image` (K-04)
- [ ] S2-7 Sunucu kiralanıyor, çıkış IP'sinden 20-30 gerçek siteye tarama testi, geçiş oranı ölçülüyor (R-07)
- [ ] S2-8 `check_runs` üretimi
- [ ] S2-9 Fixture tabanlı unit testler
- [ ] S2-10 WAF challenge yanıtı `reachability` bulgusundan ayrı sınıflandırılıyor (K-15)

## S3 — Bulgu yaşam döngüsü

- [ ] S3-1 `findings` tablosu ve durum makinesi
- [ ] S3-2 `dedup_key`, partial unique index, `normalized_target`
- [ ] S3-3 Dedup akışı, `reopened`
- [ ] S3-4 `dismissed` tekrar üretilmiyor (K-07)
- [ ] S3-5 `agency_closed` yine görülürse `open` (K-08)
- [ ] S3-6 Retry ve `pending`, `confirm_scans` tek alan (K-12)
- [ ] S3-7 `resolved_unclaimed` (K-01)
- [ ] S3-8 `expired` geçişi
- [ ] S3-9 Kova atama ve yaşlandırma (K-03)
- [ ] S3-10 Testler: dedup, yanlış pozitif, yanlış negatif

## S4 — API ve kiracı izolasyonu

- [ ] S4-1 FastAPI uygulaması, hata biçimi, sağlık kontrolü
- [ ] S4-2 Kimlik doğrulama ve JWT
- [ ] S4-3 Kiracı izolasyonu
- [ ] S4-4 Site uçları ve CSV yükleme
- [ ] S4-5 Bulgu uçları
- [ ] S4-6 Marka ayarları, fatura günü kısıtı (K-02)
- [ ] S4-7 Site kartı metrikleri
- [ ] S4-8 İzolasyon testleri

## S5 — Panel

- [ ] S5-1 Düzen, navigasyon, oturum açma
- [ ] S5-2 Site listesi
- [ ] S5-3 Bulgu görünümü, üç kova, dış link sekmesi
- [ ] S5-4 Kapatma akışı
- [ ] S5-5 Kurulum akışı ve baseline tetikleme
- [ ] S5-6 Boş ve hata durumları
- [ ] S5-7 Erişilebilirlik

## S6 — Doğrulama ve atıf

- [ ] S6-1 Hedefli tarama
- [ ] S6-2 Doğrulama kuyruğu
- [ ] S6-3 Kısmi kapanış
- [ ] S6-4 Doğrulanamadı akışı
- [ ] S6-5 Atıf akışı (K-01)
- [ ] S6-6 Doğrulama senaryoları testleri

## S7 — Rapor üretimi

- [ ] S7-1 İçerik seçimi
- [ ] S7-2 Rapor dönemi ve takvim aritmetiği (K-02, K-09)
- [ ] S7-3 Türkçe metin şablonları
- [ ] S7-4 `ongoing` kısıtları
- [ ] S7-5 Jinja şablonu ve WeasyPrint
- [ ] S7-6 Kontrast otomasyonu ve test vektörleri
- [ ] S7-7 Renkten bağımsız durum ikonları
- [ ] S7-8 Taslak dondurma
- [ ] S7-9 Testler: rapor izolasyonu, white-label, kontrast
- [ ] S7-10 Dockerfile ve WeasyPrint sistem bağımlılıkları (libpango, libcairo, libgdk-pixbuf)

## S8 — Mail ve aylık döngü

- [ ] S8-1 Mail gönderimi, PDF eki
- [ ] S8-2 SPF, DKIM, DMARC
- [ ] S8-3 Bounce yönetimi, `email_events`
- [ ] S8-4 Taslak, pencere, otomatik gönderim
- [ ] S8-5 Hatırlatma maili ve takvim hesabı (K-02)
- [ ] S8-6 Taramanın hafta içine dağıtılması (R-02)
- [ ] S8-7 Taslak düzenleme
- [ ] S8-8 Uçtan uca döngü testi
- [ ] S8-9 Yedekleme: gece `pg_dump` R2'ye, 30 gün saklama, geri yükleme bir kez deneniyor
- [ ] S8-10 İzleme: Sentry, cron'lar için Healthchecks.io ping'leri (haftalık tarama, rapor gönderimi, doğrulama kuyruğu)
- [ ] S8-11 Dağıtım akışı: GitHub Actions, GHCR, sunucuda compose güncelleme, `alembic upgrade head`

## S9 — Modüller ve olgunlaşma

- [ ] S9-1 WordPress modülü
- [ ] S9-2 KVKK modülü (K-06)
- [ ] S9-3 Düşük öncelikli kontroller
- [ ] S9-4 Rapor doluluk skoru
- [ ] S9-5 Site bazlı konfigürasyon
- [ ] S9-6 Rapor arşivi
- [ ] S9-7 Desen fixture testleri
- [ ] S9-8 Dış link kontrolü, ayrı istek bütçesiyle, `info` modunda (K-05, S2'den taşındı)

---

## Karar günlüğü

Spec'ten sapan ya da spec'te eksik olan kararlar. Hepsi 2 Ekim 2026 incelemesinden çıktı ve spec'e işlenmesi gerekiyor.

| No | Karar | Gerekçe | Nerede |
|---|---|---|---|
| K-01 | Taramada kaybolan ve ajansın kapattım demediği bulgu için `resolved_unclaimed` durumu, ajansa sahiplenme sorusu | Spec'te sadece `agency_closed` üzerinden `verified_closed` yolu var. WordPress kendini güncelleyince ya da hosting SSL'i yenileyince düzelme hiçbir rapora girmiyor, bulgu 90 gün panelde ölü duruyor | S3-7, S6-5 |
| K-02 | Fatura günü ofsetleri takvim aritmetiğiyle, `billing_day` 1-28 kısıtı veritabanında | `billing_day - 6` düz çıkarmayla hesaplanırsa fatura günü 8'den küçük ajanslarda rapor hiç üretilmiyor | S4-6, S7-2, S8-5 |
| K-03 | Kova sıralamasına yaşlandırma puanı | Spec "Sırada kovası haftalık ritimle Şimdi'ye taşınır" diyor ama `(-weight, first_seen)` sıralaması düşük ağırlıklı maddeyi hiç yukarı çıkarmıyor | S3-9, `config/scanning.yml` |
| K-04 | `heavy_page` yerine `heavy_image`, tek görsel 1MB üstü | Sayfa toplam ağırlığı için statik dosyaları çekmek gerekiyor, keşif kuralları atlıyor ve 1 istek/sn sınırı 40 kaynaklı sayfada 40 saniye demek | S2-6, `config/checks.yml` |
| K-05 | Dış link kontrolü `info` modunda, ayrı istek bütçesiyle | Ajansın kontrolünde değil, bot engelleyen hedeflerde yanlış pozitif üretiyor, sayfa limitine de dahil değil | S2-7, `config/` |
| K-06 | KVKK kontrolleri `check_only`, panele bulgu düşmüyor | Çerez banner'ı ve rıza metinleri çoğunlukla JavaScript ile basılıyor, `selectolax` JS çalıştırmıyor. Raporun değeri "kontrol yapıldı" satırında | S9-2, `config/checks.yml` |
| K-07 | `dismissed` bulgular dedup sorgusuna dahil | Spec §5 "tekrar üretilmez" diyor, §9'daki sorgu `dismissed`'ı dışarıda bırakıyor, madde bir hafta sonra yeni kayıt olarak geri geliyor | S3-4 |
| K-08 | `agency_closed` bulgu haftalık taramada yine görülürse `open`'a döner | Mevcut akışta doğrulama gecikirse tarama sorunu görüyor ama sistem yok sayıyor | S3-5 |
| K-09 | Rapor dönemi taslaktan taslağa | Spec dönemi fatura gününe bağlıyor ama taslak 6 gün önce donuyor, aradaki kapanışlar bir ay gecikmeli görünüyor | S7-2 |
| K-10 | White-label sınırı yeniden tanımlanacak: gönderen adresi de sızdırıyor | PDF temiz ama mail `no-reply@mail.seestatus.app` adresinden gidiyor, KOBİ gönderen adresinde aracıyı görüyor. Seçenekler: ajans bazlı alt alan adı ya da DKIM'i üst pakette zorunlu kılmak | açık karar A-02 |
| K-11 | `users`, `email_events`, `site_config` tabloları ekleniyor | Spec'te JWT var ama kullanıcı tablosu yok, bounce yönetimi var ama kaydı yok, site bazlı konfigürasyon hiç yok | S1-2 |
| K-12 | `fp_risk` ve `needs_confirm` yerine tek alan: `confirm_scans` | İki mekanizmanın ilişkisi spec'te tanımsız, hangisinin kazandığı belirsiz | S3-6, `config/checks.yml` |
| K-13 | Barındırma: tek VPS üstünde docker compose, veritabanı da aynı makinede. Mail dışarıdan alınıyor | Yönetilen Postgres'in ücretsiz kademeleri 8 milyon satırlık yıllık hacmi ve gece patlayan yük profilini kaldırmıyor. Render benzeri platformlarda aynı yapı 30-45 dolar, tek sunucuda 5. Sabit çıkış IP'si de taramanın ön şartı | A-03 kapandı, S8-11 |
| K-14 | `pages` ham kaydı 8 hafta saklanıyor, karşılaştırma için URL bazında özet tablo tutuluyor | Haftada 150 bin satır, yılda 8 milyon. Spec'te saklama politikası yok. Karşılaştırmaya giren tek şey `content_hash`, `status_code` ve `ttfb_ms`. Bulgular, `check_runs` ve `reports` hiç silinmez | S1-10 |
| K-15 | WAF challenge yanıtı `reachability` bulgusu üretmiyor, ayrı "taranamıyor" durumu oluyor | Hedef sitelerin bir kısmı Cloudflare arkasında, veri merkezi IP'sinden gelen istek challenge sayfasına düşüyor. `selectolax` challenge çözemez. Bunu erişim arızası saymak doğrudan yanlış pozitif üretir ve KOBİ raporuna gidemez | S2-11 |
| K-16 | Mail gönderimi transactional sağlayıcıdan (SES ya da Postmark), `mail.seestatus.app` DKIM ile doğrulanıyor | VPS üstünde kendi SMTP'sini işletmek teslim edilebilirliği bitiriyor: Hetzner IP blokları işaretli, 25. port kapalı. Spec'in modeli değişmiyor, sadece SMTP sunucusunu biz işletmiyoruz. Hacim ayda ~1.200 mail | S8-1, S8-2 |

## Açık kararlar

Kod yazmayı şu an engellemeyenler ama belirtilen sprintten önce kapatılması gerekenler.

| No | Karar | Gereken tarih | Not |
|---|---|---|---|
| A-01 | Panel teknolojisi: sunucu tarafı Jinja ve htmx mi, ayrı SPA mi | S5 başlamadan | Tek kişilik ekipte Jinja ve htmx öneriliyor, SPA seçilirse S5 40 saate çıkar |
| A-02 | Mail white-label sınırı (K-10) | S8 başlamadan | Gönderen adresinde SeeStatus görünecek mi, görünmeyecekse maliyeti ne. Sağlayıcı seçimi (K-16) bu kararı kapatmıyor |
| A-03 | Altyapı bütçesi ve barındırma | kapandı (2 Ekim) | K-13, aşağıdaki altyapı bölümü |
| A-04 | Fiyat kademesi ve site başına ücret | İlk ajans öncesi | 10 site 2.750 TL belli, 25 siteli ajansta marj eriyor |
| A-05 | Birim ekonomisi ve operasyonel tavan | İlk ajans öncesi | Tek kişiyle kaç ajans taşınır, başabaş kaç ajans |
| A-06 | İlk beş ajans nereden bulunacak | S8 bitmeden | Ürün dokümanının kendi tespiti: en büyük risk mimaride değil burada |

## Riskler

| No | Risk | Durum |
|---|---|---|
| R-01 | Yanlış pozitif oranı ilk aylarda yüksek olacak, simülasyonda filtre öncesi yüzde 21 | Takip ediliyor. Hedef panele düşen bulgularda yüzde 5 altı. S3 sonunda ölçülecek |
| R-02 | Haftalık tarama tek gecede bitmiyor. 200 sayfa ve 1 istek/sn ile site başına 4 dakika, global 3 eşzamanlı. 300 site 7 saat, 750 site 17 saat | S8-6'da taramayı hafta içine dağıtarak çözülecek |
| R-03 | WeasyPrint Windows'ta GTK bağımlılığı istiyor | Rapor üretimi konteyner içinde çalışacak, yerel kuruluma zaman harcanmayacak |
| R-04 | Yerel Python 3.13, spec 3.12 diyor, CI 3.12 kullanıyor | Yerelde de 3.12 kurulacak ya da spec 3.13'e güncellenecek. S1'de kapatılacak |
| R-05 | Tek kişilik ekip, haftada 15 saat, tam zamanlı iş devam ediyor | Plan buna göre yapıldı. İki hafta üst üste kaçırılırsa plan baştan gözden geçirilir |
| R-06 | Ajansın ilgisi siteler arasında eşit değil, bazı raporlar zayıf kalacak | Doluluk skoru (S9-4) görünür kılıyor ama çözmüyor |
| R-07 | Veri merkezi IP'sinden tarama WAF tarafından engellenebilir. Hedef kitle Türkiye'deki KOBİ siteleri, önemli bir kısmı Cloudflare arkasında | S2-10'da ölçülecek. Geçiş oranı kötü çıkarsa mimari kararı değişir, bunu dört ay sonra öğrenmek istemiyoruz. Azaltma: sabit çıkış IP'si ve izin listesi talimatı (S5-5), bot sayfası, challenge ayrımı (S2-11) |
| R-08 | Tek sunucu, tek hata noktası. Disk dolarsa ya da makine giderse tarama ve rapor durur | Kabul edilen risk. Karşılığı gece yedeği (S8-9) ve cron izlemesi (S8-10). On beş ajansı geçtiğinde yeniden değerlendirilecek |

## Altyapı

Karar K-13. Fiyatlar yaklaşık, kurulum sırasında doğrulanacak.

```
Hetzner CX22 (2 vCPU, 4 GB RAM, 40 GB disk)
├── caddy     TLS, panel ve API önünde, Let's Encrypt otomatik
├── api       FastAPI (uvicorn)
├── worker    arq, tarama ve rapor görevleri
├── db        PostgreSQL 16
└── redis     kuyruk
```

| Kalem | Aylık | Not |
|---|---|---|
| Hetzner CX22 | ~5 dolar | 15 ajansı geçince CPX21, ~10 dolar |
| Hetzner otomatik yedek | ~1 dolar | Haftalık snapshot |
| Cloudflare DNS | 0 | Mail alt alan adı proxy'siz kalacak |
| Cloudflare R2 | 0 | Yedekler, ajans logoları, PDF arşivi. Ücretsiz kademe 10 GB |
| Amazon SES | ~1 dolar | Üretim erişimi başvuru gerektiriyor, onay 1-2 gün |
| Postmark (alternatif) | ~15 dolar | SES onayı gecikirse. 10 bin mail, kurulumu daha basit |
| seestatus.app | ~1 dolar | Yıllık ~14 dolar |
| Sentry, Healthchecks.io | 0 | Ücretsiz kademeler |

SES ile toplam 8, Postmark ile 22 dolar civarı.

Ortamlar: yerelde docker compose, uzakta üretim. Ayrı staging sunucusu ilk yıl alınmıyor, gerekirse aynı makinede ikinci compose projesi ve ayrı veritabanı. Secrets sunucudaki `.env` dosyasında, izinler 600.

`.app` uzantısı HSTS preload listesinde, HTTPS zorunlu. Caddy bunu kendisi hallediyor.

Altyapı işlerinin sprint dağılımı: sunucu ve IP testi S2-10, Dockerfile S7-10, mail ve DNS S8-1 ve S8-2, yedekleme S8-9, izleme S8-10, dağıtım akışı S8-11.

## Günlük

| Tarih | Ne oldu |
|---|---|
| 2 Ekim 2026 | Repo kuruldu, S0 tamamlandı. Teknik spec sprintlere bölündü. İnceleme sonucu 12 karar kaydedildi, 6 açık karar ve 6 risk listelendi |
| 2 Ekim 2026 | Altyapı kararı verildi (K-13, K-14, K-15, K-16). A-03 kapandı. Sunucu ve IP testi S2'ye, saklama politikası S1'e, dağıtım ve izleme işleri S8'e eklendi. İki yeni risk: R-07 WAF engeli, R-08 tek sunucu |
| 18 Aralık 2026 | Prototip kararı: önce yapılabilirlik testi, aktif takip `sprint.md`. Prototip sprint 1 (crawler) repoya girdi. Prod iskeletinin boş paketleri, compose ve `config.py` kaldırıldı; katalog ve kararlar korundu |
| 18 Aralık 2026 | Prototip sprint 2: 32 detector, bulgu yaşam döngüsü (K-01, K-03, K-05, K-07, K-08, K-12 uygulandı), HTML çıktı. Spec'ten prototip sapmaları `sprint.md` Sprint 2 bölümünde listelendi |
