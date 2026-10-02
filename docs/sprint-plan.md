# SeeStatus Sprint Planı

Bu plan `docs/teknik-spec.md` dosyasının sprintlere bölünmüş hali. Kapsam, bitiş kriterleri ve saat tahminleri burada. Günlük takip `progress.md` dosyasında yapılır.

## Ritim

Sprint boyu iki hafta, haftada 15 saat, sprint başına 30 saat. Her sprintin bir bitiş kriteri var ve o kriter karşılanmadan sonraki sprinte geçilmiyor. Sprint içinde iş eklenirse başka bir iş çıkar, saat bütçesi sabit.

İş kimlikleri (`S1-3` gibi) `progress.md` içindeki kutularla aynıdır. Yeni iş eklenirse iki dosyaya da aynı kimlikle yazılır.

| Sprint | Kapsam | Saat | Tarih (plan) | Spec fazı |
|---|---|---|---|---|
| S0 | İskelet ve konfigürasyon | 6 | 2 Ekim 2026 | hazırlık |
| S1 | Veri modeli ve tarama çekirdeği | 32 | 5-18 Ekim | Faz 1 |
| S2 | Detector arayüzü ve kontroller | 32 | 19 Ekim - 1 Kasım | Faz 1 |
| S3 | Bulgu yaşam döngüsü | 30 | 2-15 Kasım | Faz 1 |
| S4 | API ve kiracı izolasyonu | 28 | 16-29 Kasım | Faz 2 |
| S5 | Panel | 30 | 30 Kasım - 13 Aralık | Faz 2 |
| S6 | Doğrulama ve atıf | 26 | 14-27 Aralık | Faz 2 |
| S7 | Rapor üretimi | 32 | 28 Aralık - 10 Ocak 2027 | Faz 3 |
| S8 | Mail, altyapı ve aylık döngü | 36 | 11-31 Ocak 2027 (2,5 hafta) | Faz 3 |
| S9 | Modüller ve olgunlaşma | 33 | 1-14 Şubat 2027 | Faz 4 |

Toplam 285 saat, yaklaşık 19 hafta. Ürünün satılabilir hale geldiği nokta S8 sonu, yani planda 31 Ocak 2027. Tarihler tahmin, `progress.md` gerçeği tutuyor.

Dört sprint 30 saatlik bütçenin üstünde, sebebi altyapı işlerinin plana sonradan girmesi (karar K-13). S8 en çok taşan sprint, o yüzden iki buçuk hafta olarak yazıldı. Daha fazla kısmak gerekirse ilk aday S8-7 taslak düzenleme, ikincisi S9-6 rapor arşivi. Bu karar ilgili sprint başlarken verilir, şimdi değil.

Teknik spec'in dört fazı bu sprintlere şöyle oturuyor: Faz 1 tarama çekirdeği (S1-S3), Faz 2 panel ve doğrulama (S4-S6), Faz 3 rapor hattı (S7-S8), Faz 4 modüller (S9).

---

## S0 — İskelet ve konfigürasyon

**Hedef:** Sprint 1'e kod yazarak başlanabilecek bir repo.

| İş | Saat |
|---|---|
| S0-1 Repo, `.gitignore`, README, CI (ruff + pytest) | 2 |
| S0-2 `pyproject.toml`, bağımlılıklar, Docker compose (Postgres 16, Redis 7) | 1 |
| S0-3 Ayarlar katmanı (`config.py`), ortam değişkenleri örneği | 1 |
| S0-4 Kontrol katalogu ve tarama politikaları YAML olarak (`config/`) | 1 |
| S0-5 Katalog yükleyici ve doğrulama testleri | 1 |

**Bitiş kriteri:** `pytest` ve `ruff check .` yeşil, `docker compose up -d` ile veritabanı ve kuyruk ayakta.

**Not:** Katalog YAML'ı spec §7'nin birebir karşılığı değil. Dört kontrol incelemede değişti, gerekçeleri `progress.md` karar günlüğünde (K-04, K-05, K-06).

---

## S1 — Veri modeli ve tarama çekirdeği

**Hedef:** Tek bir site baştan sona taranıyor, sayfalar veritabanında.

| İş | Saat |
|---|---|
| S1-1 SQLAlchemy modelleri: `agencies`, `sites`, `scans`, `pages`, `check_runs` | 4 |
| S1-2 Spec'te eksik olan tablolar: `users`, `email_events`, `site_config` (K-11) | 3 |
| S1-3 Alembic kurulumu ve ilk migration | 2 |
| S1-4 `httpx` fetcher: HTTP/2, manuel yönlendirme takibi, timeout, hata sınıflandırma | 4 |
| S1-5 Keşif: robots.txt, sitemap (limit 200), yoksa BFS depth 3, origin kilidi, URL normalizasyonu | 6 |
| S1-6 Politeness: site başına 1 istek/sn, global 3 site, 429/503 backoff | 3 |
| S1-7 Tarama orkestrasyonu: `scans` kaydı, `partial` ve `failed` durumları, sayfa kaydetme | 4 |
| S1-8 arq worker ve ilk görev: `scan_site(site_id, kind)` | 2 |
| S1-9 Testler: keşif fixture'ları, normalizasyon, politeness zamanlaması | 2 |
| S1-10 `pages` saklama politikası: ham kayıt 8 hafta, URL bazında özet tablo (K-14) | 2 |

**Bitiş kriteri:** Gerçek bir WordPress sitesi `weekly` taramada 200 sayfa sınırına uyarak taranıyor, `pages` tablosu doluyor, ikinci tarama birinciyi bozmuyor. Baseline taraması bulgu üretmiyor (spec §2.4).

**Dikkat:** Bu sprintin en riskli parçası keşif. Sitemap'i bozuk, yönlendirmesi döngülü, trailing slash'ı tutarsız siteler normalizasyonu zorlar. Buraya ayrılan 6 saat optimistik, taşarsa S1-9 testleri S2'ye kayar, model işleri kaymaz.

---

## S2 — Detector arayüzü ve kontroller

**Hedef:** Katalogdaki kritik ve orta kontroller çalışıyor, her biri ayrı test edilebiliyor.

| İş | Saat |
|---|---|
| S2-1 `Detector` protokolü, `ScanContext`, `CheckResult` | 3 |
| S2-2 Detector kayıt mekanizması: katalog satırı + fonksiyon eşleşmesi, eksikse hata | 2 |
| S2-3 Kritik kontroller: `reachability`, `ssl_expiry`, `ssl_chain`, `accidental_noindex`, `nav_404` | 6 |
| S2-4 Orta kontroller, HTML tarafı: `missing_title`, `missing_meta_desc`, `h1_problem`, `canonical_problem`, `mixed_content`, `form_action_broken` | 5 |
| S2-5 Orta kontroller, ağ tarafı: `broken_internal_link`, `redirect_chain`, `redirect_loop`, `slow_ttfb`, `security_headers`, `sitemap_missing` | 5 |
| S2-6 `heavy_image`: HTML'den görsel listesi, HEAD ile boyut (K-04) | 2 |
| S2-7 Sunucu kiralanıyor, çıkış IP'sinden 20-30 gerçek siteye tarama testi, geçiş oranı ölçülüyor (R-07) | 3 |
| S2-8 `check_runs` üretimi: bulgu çıkmasa da her kontrol satır yazar | 2 |
| S2-9 Fixture tabanlı unit testler, her detector için en az bir pass ve bir fail | 2 |
| S2-10 WAF challenge yanıtı `reachability` bulgusundan ayrı sınıflandırılıyor (K-15) | 2 |

**Bitiş kriteri:** Sabit HTML fixture'ları ile her detector doğru sonucu dönüyor. Temiz bir sitede 20'den fazla `check_runs` satırı çıkıyor (spec §7). Sunucunun çıkış IP'sinden gerçek sitelere yapılan taramanın geçiş oranı ölçülmüş ve yazılmış oluyor.

**Dikkat:** S2-7 bu sprintin en önemli işi, kontrollerden bile önemli. Veri merkezi IP'sinden gelen istekler WAF tarafından engellenirse ürünün tarama modeli değişir. Bu bilgiyi dördüncü ayda değil ikinci sprintte almak istiyoruz. Spec'teki dış link kontrolü bu yüzden S9'a kaydı, yerine bu iş geldi.

---

## S3 — Bulgu yaşam döngüsü

**Hedef:** Bulgular doğru durumda, tekrarlamıyor, kovalara doğru dağılıyor. Faz 1'in bitişi.

| İş | Saat |
|---|---|
| S3-1 `findings` tablosu, durum makinesi, geçiş kuralları | 4 |
| S3-2 `dedup_key`, partial unique index, `normalized_target` kuralları (grup hedefli kontroller dahil) | 4 |
| S3-3 Dedup akışı: `last_seen`, `confirm_count`, kanıt tazeleme, `reopened` | 4 |
| S3-4 `dismissed` bulgular dedup sorgusuna dahil, tekrar üretilmiyor (K-07) | 2 |
| S3-5 `agency_closed` bulgu taramada yine görülürse `open`'a dönüyor (K-08) | 2 |
| S3-6 Retry politikası ve `pending` mekanizması, `confirm_scans` tek alan (K-12) | 4 |
| S3-7 `resolved_unclaimed`: taramada kaybolan ve ajans sahiplenmemiş bulgular (K-01) | 3 |
| S3-8 `expired` geçişi, 90 gün | 1 |
| S3-9 Kova atama, yaşlandırma puanı ve `now` kapasitesi (K-03) | 4 |
| S3-10 Testler: dedup 4 tarama 1 kayıt, timeout simülasyonu, kapalı site yanlış negatif testi | 2 |

**Bitiş kriteri:** Spec §18'in şu testleri geçiyor: dedup, yanlış pozitif, yanlış negatif, durum makinesi. Dört ardışık taramada aynı bulgu tek kayıt üretiyor ve `confirm_count` dörde çıkıyor.

---

## S4 — API ve kiracı izolasyonu

**Hedef:** Panelin konuşacağı API hazır, bir ajans başkasının verisini göremiyor.

| İş | Saat |
|---|---|
| S4-1 FastAPI uygulaması, hata biçimi, sağlık kontrolü | 2 |
| S4-2 Kimlik doğrulama: kullanıcı, parola özeti, JWT, oturum yenileme | 5 |
| S4-3 Kiracı izolasyonu: her sorguda `agency_id` zorunlu, ortak bağımlılık | 4 |
| S4-4 Site uçları: liste, ekle, güncelle, CSV ile toplu yükleme | 5 |
| S4-5 Bulgu uçları: kova ve durum filtresi, kapatma, kapsam dışı, devam eden işareti | 5 |
| S4-6 Marka ayarları: logo yükleme, renk, reply-to, fatura günü (1-28 kısıtı, K-02) | 3 |
| S4-7 Site kartı metrikleri: açık bulgu sayısı, kova dağılımı, son tarama | 2 |
| S4-8 İzolasyon testleri: A ajansının tokenı ile B ajansının kayıtlarına erişim denemeleri | 2 |

**Bitiş kriteri:** Spec §18 kiracı izolasyonu testi geçiyor. CSV ile 10 site tek istekte yükleniyor.

---

## S5 — Panel

**Hedef:** Ajansın işini panelden yapabildiği ilk sürüm.

Panel teknolojisi S5 başlamadan kararlaştırılacak (bkz. `progress.md` açık kararlar). Saatler sunucu tarafında render edilen Jinja ve htmx varsayımıyla verildi, ayrı bir SPA seçilirse bu sprint 40 saate çıkar.

| İş | Saat |
|---|---|
| S5-1 Düzen, navigasyon, oturum açma ekranı | 4 |
| S5-2 Site listesi, durum göstergeleri, son tarama bilgisi | 4 |
| S5-3 Bulgu görünümü: üç kova, kanıt detayı, dış link sekmesi | 7 |
| S5-4 Kapatma akışı: işaretleme, doğrulama bekliyor durumu, sonuç bildirimi | 5 |
| S5-5 Kurulum akışı: ajans kaydı, site ekleme, logo ve renk, baseline taramasının tetiklenmesi | 6 |
| S5-6 Boş durumlar ve hata durumları | 2 |
| S5-7 Erişilebilirlik: durum göstergeleri renk dışında da okunuyor | 2 |

**Bitiş kriteri:** Hesabı olmayan bir ajans kurulumu tamamlayıp ilk haftalık taramayı bekleyebiliyor, panelde bulguları görüp kapatabiliyor.

---

## S6 — Doğrulama ve atıf

**Hedef:** Kapanışlar doğrulanıyor, kendi kendine düzelen sorunlar kayboluyor değil, sahiplenilebiliyor. Faz 2'nin bitişi.

| İş | Saat |
|---|---|
| S6-1 Hedefli tarama: sadece ilgili URL'ler ve ilgili kontrol | 5 |
| S6-2 Doğrulama kuyruğu, 15 dakikalık cron, sonuç durumları | 4 |
| S6-3 Kısmi kapanış: `evidence.targets` listesi, liste boşalmadan kapanmıyor | 5 |
| S6-4 Doğrulanamadı akışı: panele geri dönüş ve uyarı | 3 |
| S6-5 Atıf akışı: `resolved_unclaimed` bulgular için "bunu siz mi yaptınız" işareti (K-01) | 5 |
| S6-6 Testler: temiz, kısmi ve başarısız doğrulama senaryoları | 4 |

**Bitiş kriteri:** Ajans bulguyu kapatıyor, sistem doğruluyor, kısmi kapanış panele geri dönüyor. Kendi kendine düzelen bir bulgu ajansa sorularak `verified_closed` olabiliyor.

---

## S7 — Rapor üretimi

**Hedef:** Ajansın markasıyla, kurallara uyan bir PDF çıkıyor.

| İş | Saat |
|---|---|
| S7-1 İçerik seçimi: iyileştirmeler, kontrol kayıtları, devam edenler | 4 |
| S7-2 Rapor dönemi: taslaktan taslağa, takvim aritmetiği (K-02, K-09) | 3 |
| S7-3 Türkçe metin şablonları (`check_id` başına improvement, ongoing, check) | 4 |
| S7-4 `ongoing` kısıtları: varsayılan kapalı, en fazla 3, sayı ve detay yok, 2 rapor sınırı | 3 |
| S7-5 Jinja şablonu ve WeasyPrint PDF, tek sayfa hedefi | 6 |
| S7-6 Kontrast otomasyonu, `darken_until`, test vektörleri (`#FFD700`, `#00FF00`, `#FFFFFF`, `#000000`) | 4 |
| S7-7 Durum ikonları: renkten bağımsız okunuyor | 2 |
| S7-8 Taslak dondurma: `reports.payload`, gönderimde canlı veriye bakılmıyor | 2 |
| S7-9 Testler: rapor izolasyonu (`open` bulgu PDF'e girmiyor), white-label string araması, kontrast | 2 |
| S7-10 Dockerfile ve WeasyPrint sistem bağımlılıkları (libpango, libcairo, libgdk-pixbuf) | 2 |

**Bitiş kriteri:** Spec §18'in rapor izolasyonu, kontrast, dondurma ve white-label testleri geçiyor. Üretilen PDF'in metninde "SeeStatus" geçmiyor.

**Not:** WeasyPrint Windows'ta GTK bağımlılığı istiyor. Rapor üretimi konteyner içinde çalıştırılacak, yerel kuruluma zaman harcanmayacak.

---

## S8 — Mail, altyapı ve aylık döngü

**Hedef:** Bir ajansın 10 sitesi için aylık döngü baştan sona kendiliğinden tamamlanıyor. Faz 3'ün bitişi, ürünün satılabilir hale geldiği nokta.

| İş | Saat |
|---|---|
| S8-1 Mail gönderimi: gönderen adı ajans, `Reply-To` ajans adresi, PDF eki | 4 |
| S8-2 SPF, DKIM, DMARC kurulumu ve teslim testleri | 4 |
| S8-3 Bounce ve hata yönetimi: `email_events`, 3 deneme, hard bounce işaretleme | 4 |
| S8-4 Taslak, 72 saatlik pencere, otomatik gönderim, elle onayla hemen gönderme | 5 |
| S8-5 Hatırlatma maili, fatura gününe göre takvim hesabı (K-02) | 3 |
| S8-6 Haftalık taramanın hafta içine dağıtılması (R-02) | 3 |
| S8-7 Taslak düzenleme: madde metni değiştirme, madde çıkarma, `payload` güncelleme | 3 |
| S8-8 Uçtan uca döngü testi: 10 site, bir ay, hatasız | 2 |
| S8-9 Yedekleme: gece `pg_dump` R2'ye, 30 gün saklama, geri yükleme bir kez deneniyor | 3 |
| S8-10 İzleme: Sentry, cron'lar için Healthchecks.io ping'leri | 2 |
| S8-11 Dağıtım akışı: GitHub Actions, GHCR, sunucuda compose güncelleme, `alembic upgrade head` | 3 |

**Bitiş kriteri:** 10 site bir aylık döngüyü hatasız tamamlıyor. Rapor fatura gününden 3 gün önce, ajans hiç dokunmasa bile gidiyor. Gece yedeği alınıyor, bir kez geri yüklenmiş oluyor, cron'lardan biri çalışmazsa haber geliyor.

**Not:** Mail gönderimi transactional bir sağlayıcıdan yapılıyor (K-16). SES'in üretim erişimi başvuru gerektiriyor ve onay bir iki gün sürüyor, o yüzden başvuru S7 sırasında yapılacak. Denenmemiş yedek yedek sayılmıyor, S8-9 geri yükleme denemesini içeriyor.

---

## S9 — Modüller ve olgunlaşma

**Hedef:** Satışta fark yaratan modüller ve ajansı siteleri ihmal etmekten alıkoyan geri bildirim.

| İş | Saat |
|---|---|
| S9-1 WordPress tespiti ve modül kontrolleri | 6 |
| S9-2 KVKK modülü, desen listeleri konfigürasyondan, hepsi `check_only` (K-06) | 6 |
| S9-3 Düşük öncelikli kontroller (`missing_alt`, `missing_lang`, `missing_favicon`, tekrar eden title ve description) | 4 |
| S9-4 Rapor doluluk skoru, site bazında | 4 |
| S9-5 Site bazlı konfigürasyon: kontrol kapatma, özel crawl-delay, hariç tutulan yollar | 5 |
| S9-6 Rapor arşivi ve geçmiş raporların indirilmesi | 3 |
| S9-7 KVKK ve WordPress desenleri için fixture testleri | 2 |
| S9-8 Dış link kontrolü, ayrı istek bütçesiyle, `info` modunda (K-05, S2'den taşındı) | 3 |

**Bitiş kriteri:** WordPress sitelerinde modül kontrolleri çalışıyor, raporda "KVKK uyum kontrolü yapıldı" satırı görünüyor, doluluk skoru panelde.

---

## Bu plana girmeyenler

Teknik spec'in "sonraki sürüm" başlığındakiler burada yok: Playwright akış testleri, repo entegrasyonu, LLM ifade katmanı, ajansın kendi DKIM'i ile gönderim, ajansın şablonu düzenleyebilmesi, site limiti kademeleri. Bunların hiçbiri S9 bitmeden başlamıyor.

Ürün dokümanındaki iş kararları da plan dışı: fiyat kademesi, birim ekonomisi, operasyonel tavan, ilk beş ajansın nereden bulunacağı. Bunlar kod yazmayı engellemiyor ama S8 bitmeden kapatılmaları gerekiyor, çünkü S8 sonunda satılabilir bir ürün çıkıyor.

## Sprint dışı sürekli işler

Her sprintte, ayrı saat ayırmadan yürüyenler: testler işle birlikte yazılır, sprint sonunda `progress.md` güncellenir, spec'te düzeltme gerektiren bir şey bulunursa karar günlüğüne yazılır ve spec aynı gün güncellenir.
