# SeeStatus — Teknik Spesifikasyon

Bu doküman bir geliştirme ajanı için yazıldı. İş modeli, fiyatlandırma ve pazarlama kararları kapsam dışı. Burada sadece ne inşa edileceği var.

---

## 1. Sistem özeti

SeeStatus çok kiracılı (multi-tenant) bir web tarama ve raporlama servisi. Kiracı bir **ajans**. Her ajansın N adet **sitesi** var. Sistem bu siteleri periyodik tarar, **bulgu** üretir, bulguları ajansın panelinde iş listesi olarak sunar, ajans bulguyu kapattığını işaretleyince hedefli yeniden tarama ile **doğrular**, ve doğrulanmış kapanışlardan ajansın markasıyla aylık PDF rapor üretip site sahibine (son alıcı) mail atar.

İki ayrı çıktı var ve içerikleri farklı:

| Çıktı | Alıcı | İçerik | Periyot |
|---|---|---|---|
| Bulgu listesi | Ajans (panel) | Açık bulgular, ham teknik detay | Haftalık |
| PDF rapor | Site sahibi (mail) | Doğrulanmış kapanışlar + kontrol kayıtları | Aylık |

---

## 2. Değişmez sistem kuralları

Bunlar iş mantığının sert kısıtları. İhlal edilirse ürün yanlış çalışır.

1. **Açık bulgu PDF rapora giremez.** Rapora sadece `verified_closed` durumundaki bulgular ve kontrol kayıtları girer. Tek istisna, ajansın elle işaretlediği "devam eden" maddeleridir ve bunlar kategori seviyesinde, sayısız ve detaysız yazılır.
2. **Ajans beyanı tek başına kapanış değildir.** `agency_closed` durumu rapora girmez. Hedefli yeniden tarama `verified_closed` üretmeden madde rapora yazılamaz.
3. **Rapor onayı engelleyici değildir.** Taslak oluşur, 72 saatlik pencere açılır, süre dolunca otomatik gönderilir.
4. **Baseline taraması bulgu üretmez.** İlk tarama sadece referans anlık görüntüsü yazar, panele madde düşürmez.
5. **Yanlış pozitif filtresinden geçmeyen bulgu panele düşmez.**
6. **Kritik bulgular öncelik kuyruğuna girmez**, üretildikleri anda panele düşer ve bildirim tetikler.
7. **Rapor, ajansın fatura gününden 3 gün önce gönderilir.** Fatura günü ajans bazında konfigüre edilir.

---

## 3. Teknoloji yığını

| Katman | Seçim | Not |
|---|---|---|
| Dil | Python 3.12 | |
| HTTP client | `httpx` (async) | HTTP/2 açık, `follow_redirects=False` (zincir manuel takip edilir) |
| HTML parser | `selectolax` | JS çalıştırmaz |
| Kuyruk | `arq` + Redis | |
| Zamanlayıcı | `arq` cron | |
| Veritabanı | PostgreSQL 16 | |
| ORM | SQLAlchemy 2.x async | |
| Migration | Alembic | |
| Şablon | Jinja2 | |
| PDF | WeasyPrint | |
| API | FastAPI | |
| Panel | Ayrı SPA veya server-rendered, faz 1'de karar verilecek |

JS render, Lighthouse skorları ve Core Web Vitals bu yığında **yapılamaz**. Bu kontroller kataloga eklenmez.

---

## 4. Veri modeli

```
agencies
  id                uuid pk
  name              text
  slug              text unique
  logo_path         text null
  brand_color       text          -- hex, #RRGGBB
  reply_to_email    text
  billing_day       smallint      -- 1..28
  report_window_h   smallint default 72
  created_at        timestamptz

sites
  id                uuid pk
  agency_id         uuid fk -> agencies
  url               text          -- normalize edilmiş origin
  label             text
  platform          text          -- wordpress | nextjs | unknown
  owner_email       text          -- PDF raporun gideceği adres
  owner_name        text
  is_active         bool
  created_at        timestamptz

scans
  id                uuid pk
  site_id           uuid fk
  kind              text          -- baseline | weekly | targeted
  started_at        timestamptz
  finished_at       timestamptz
  status            text          -- running | ok | partial | failed
  pages_discovered  int
  pages_fetched     int
  error             text null

pages
  id                uuid pk
  scan_id           uuid fk
  url               text
  status_code       int null
  content_hash      text null     -- sha256(normalized body)
  ttfb_ms           int null
  bytes             int null
  depth             smallint
  fetch_error       text null

findings
  id                uuid pk
  site_id           uuid fk
  check_id          text          -- katalogdaki kontrol kimliği
  dedup_key         text          -- sha256(site_id|check_id|target)
  target            text          -- url, dosya yolu veya boş
  severity          text          -- critical | medium | low
  state             text          -- pending | open | agency_closed
                                  -- | verified_closed | reopened | dismissed | expired
  bucket            text          -- now | next | archive
  evidence          jsonb         -- kontrole özgü kanıt
  first_seen        timestamptz
  last_seen         timestamptz
  confirm_count     smallint      -- kaç taramada arka arkaya görüldü
  retry_count       smallint
  closed_claimed_at timestamptz null
  verified_at       timestamptz null
  agency_note       text null
  show_as_ongoing   bool default false

check_runs
  id                uuid pk
  scan_id           uuid fk
  check_id          text
  result            text          -- pass | fail | skipped | error
  detail            jsonb
  ran_at            timestamptz

reports
  id                uuid pk
  site_id           uuid fk
  period_start      date
  period_end        date
  state             text          -- draft | approved | sent | failed
  draft_created_at  timestamptz
  window_expires_at timestamptz
  sent_at           timestamptz null
  pdf_path          text null
  payload           jsonb         -- rapora giren maddelerin dondurulmuş hali

report_items
  id                uuid pk
  report_id         uuid fk
  kind              text          -- improvement | check | ongoing
  finding_id        uuid null fk
  text_tr           text
  sort_order        smallint
```

`dedup_key` unique index: `(site_id, check_id, target)` üzerinde, `state NOT IN ('verified_closed','dismissed','expired')` koşuluyla partial unique. Böylece kapanmış bir bulgu tekrar ortaya çıkarsa yeni kayıt açılabilir (reopen senaryosu).

---

## 5. Bulgu durum makinesi

```
                 ┌─────────┐
  tespit ───────▶│ pending │   (confirm_count < 2, FP riski yüksek kontroller)
                 └────┬────┘
                      │ ikinci taramada da görüldü
                      ▼
                 ┌────────┐
                 │  open  │◀──────────────┐
                 └───┬────┘               │
      ajans işaretledi│                   │ doğrulama başarısız
                      ▼                   │
             ┌────────────────┐           │
             │ agency_closed  │───────────┘
             └───────┬────────┘
                     │ hedefli tarama temiz döndü
                     ▼
            ┌──────────────────┐
            │ verified_closed  │
            └────────┬─────────┘
                     │ sonraki taramada tekrar görüldü
                     ▼
               ┌──────────┐
               │ reopened │  (open gibi davranır, rapor geçmişi korunur)
               └──────────┘
```

Ek geçişler:
- `open → dismissed`: ajans "bu bizim işimiz değil" işaretledi. Rapora girmez, tekrar üretilmez.
- `open → expired`: 90 gün boyunca `last_seen` güncellenmemiş. Site değişmiş, kontrol artık uygulanmıyor.
- `pending → open`: `confirm_count >= 2`.
- `pending` durumundaki bulgu panele **düşmez**.

---

## 6. Tarama motoru

### Keşif

```
1. robots.txt çek, sitemap.xml referansını ara
2. sitemap varsa URL'leri oradan al (limit: 200)
3. sitemap yoksa ana sayfadan BFS, depth <= 3
4. Aynı origin dışına çıkma (subdomain dahil değil)
5. Query string'li URL'leri normalize et, utm_* parametrelerini at
6. Statik dosya uzantılarını atla: jpg png gif webp svg css js woff ttf pdf zip
```

### Politeness

```python
PER_SITE_CONCURRENCY = 1
PER_SITE_DELAY_MS = 1000
GLOBAL_SITE_CONCURRENCY = 3
REQUEST_TIMEOUT_S = 20
USER_AGENT = "SeeStatus/1.0 (+https://seestatus.app/bot)"
MAX_PAGES_PER_SCAN = 200
```

`robots.txt` içindeki `Crawl-delay` direktifi varsa `PER_SITE_DELAY_MS` yerine o kullanılır.

429 veya 503 dönerse: exponential backoff, 3 deneme, sonra taramayı `partial` olarak kapat.

### Zamanlama

| İş | Cron | Not |
|---|---|---|
| Haftalık tarama | `0 3 * * 1` | Site bazında 0-90 dk jitter |
| SSL kontrolü | `0 6 * * *` | Günlük, sadece sertifika, sayfa çekmez |
| Erişim kontrolü | `*/30 * * * *` | Sadece ana sayfa HEAD isteği |
| Doğrulama kuyruğu | `*/15 * * * *` | `agency_closed` bekleyenler |
| Rapor taslağı | Günlük 09:00 | `billing_day - 6` olan ajanslar |
| Rapor gönderimi | Saatlik | Penceresi dolan taslaklar |
| Hatırlatma maili | Günlük 10:00 | `billing_day - 8` |

Jitter önemli. Bütün siteler aynı anda taranırsa hem bizim çıkış IP'miz hem hedef sunucular sıkışır.

---

## 7. Kontrol katalogu

Her kontrol şu alanlara sahip: `id`, `severity`, `fp_risk`, `needs_confirm`, `target_type`, `evidence_schema`.

`fp_risk: high` olan kontroller `pending` durumunda başlar ve `confirm_count >= 2` olmadan `open` olmaz.

### Kritik

| check_id | Tespit | fp_risk | Kanıt |
|---|---|---|---|
| `reachability` | Ana sayfa 5xx, bağlantı reddi, DNS hatası | high | `{status, error, attempts}` |
| `ssl_expiry` | Sertifika bitişine 30/14/7 gün | low | `{expires_at, days_left, issuer}` |
| `ssl_chain` | Eksik intermediate, hostname uyuşmazlığı | low | `{error_type, cn, san}` |
| `accidental_noindex` | `robots.txt` içinde `Disallow: /` veya ana sayfada `<meta name=robots content=noindex>` | low | `{source, directive}` |
| `nav_404` | Ana sayfa navigasyonundan linkli URL 404 | medium | `{url, anchor_text, status}` |

`accidental_noindex` özel bir durum: staging'den canlıya geçişte sık oluyor ve aylarca fark edilmiyor. Tespit edildiğinde kritik bildirim tetiklenir.

### Orta

| check_id | Tespit | fp_risk |
|---|---|---|
| `broken_internal_link` | İç link 404/410 | low |
| `broken_external_link` | Dış link 404/410 | high |
| `mixed_content` | HTTPS sayfada `http://` ile kaynak (img, script, link, iframe) | low |
| `redirect_chain` | 3+ hop | low |
| `redirect_loop` | Döngü tespit edildi | low |
| `missing_title` | `<title>` yok veya boş | low |
| `missing_meta_desc` | Yok veya boş | low |
| `h1_problem` | H1 yok veya birden fazla | low |
| `canonical_problem` | Yok, veya başka origin'e işaret ediyor | low |
| `sitemap_missing` | `sitemap.xml` 404 veya robots.txt'te referanssız | low |
| `form_action_broken` | `<form>` action boş veya `mailto:` | low |
| `security_headers` | HSTS, X-Frame-Options, X-Content-Type-Options eksik | low |
| `slow_ttfb` | TTFB > 2000ms | high |
| `heavy_page` | Sayfa toplam > 3MB veya tek görsel > 1MB | low |

`broken_external_link` ayrı raporlanır çünkü ajansın kontrolünde değil. Panelde ayrı sekme, PDF raporda "bilgilendirme" bölümü.

### Düşük

| check_id | Tespit |
|---|---|
| `missing_alt` | `<img>` alt yok veya boş |
| `missing_lang` | `<html lang>` yok |
| `missing_favicon` | Favicon referansı yok veya 404 |
| `duplicate_title` | Aynı title birden fazla sayfada |
| `duplicate_meta_desc` | Aynı description birden fazla sayfada |

### WordPress modülü

`platform = wordpress` olan sitelerde çalışır. Tespit: `wp-content` yolu, `generator` meta, `/wp-json` yanıtı.

| check_id | Tespit | severity |
|---|---|---|
| `wp_readme_exposed` | `/readme.html` 200 dönüyor | medium |
| `wp_version_leak` | `<meta name=generator>` içinde versiyon | low |
| `wp_users_endpoint` | `/wp-json/wp/v2/users` 200 ve kullanıcı listesi dönüyor | medium |
| `wp_xmlrpc_open` | `/xmlrpc.php` POST'a 200 veya 405 dışı yanıt | medium |
| `wp_debug_output` | Sayfa gövdesinde PHP notice/warning deseni | medium |

### KVKK modülü

| check_id | Tespit | severity |
|---|---|---|
| `cookie_notice_missing` | Bilinen çerez banner desenlerinden hiçbiri bulunamadı | medium |
| `privacy_policy_missing` | Gizlilik politikası sayfası yok veya footer'dan linkli değil | medium |
| `contact_info_missing` | Künye/iletişim sayfası yok | low |
| `form_consent_missing` | Formda checkbox tipinde rıza alanı yok | medium |

Desen listeleri konfigürasyondan okunur, koda gömülmez. Türkçe ve İngilizce varyantlar dahil.

### Kontrol kaydı üretimi

Her kontrol, bulgu üretsin veya üretmesin `check_runs` tablosuna satır yazar. Bu kayıtlar PDF raporun "yapılan kontroller" bölümünü besler. Temiz bir sitede bile 20+ satır çıkar.

---

## 8. Yanlış pozitif politikası

Hedef: panele düşen bulgularda yanlış pozitif oranı %5 altı.

```python
RETRY_POLICY = {
    "high":   {"attempts": 3, "delays_s": [7200, 21600]},   # 2sa, 6sa
    "medium": {"attempts": 2, "delays_s": [1800]},          # 30dk
    "low":    {"attempts": 1, "delays_s": []},
}
```

Retry aralıkları uzun tutulur. 30 saniyelik retry gece yükü kaynaklı timeout'u elemiyor, aynı anı tekrar ölçüyor.

`needs_confirm = true` olan kontroller ayrıca iki ardışık taramada görülmeden `open` olmaz. Bu iki mekanizma birlikte çalışır:

```
tarama 1: bulgu tespit edildi
  → retry (fp_risk'e göre)
  → hala varsa: state=pending, confirm_count=1
tarama 2: bulgu yine tespit edildi
  → state=open, confirm_count=2, panele düşer
```

**Yanlış negatif riski.** Filtre fazla sıkı olursa gerçek arıza gözden kaçar. Bu yüzden:
- `reachability` kontrolü ayrı ve daha sık çalışır (30 dk), tarama döngüsünü beklemez
- Arka arkaya iki taramada görülen hiçbir bulgu elenmez
- `ssl_expiry` asla `pending` durumuna girmez, sertifika verisi deterministik

---

## 9. Dedup

```python
dedup_key = sha256(f"{site_id}|{check_id}|{normalized_target}")
```

`normalized_target` kurallari:
- URL ise: origin + path, query ve fragment atılır
- Dosya yolu ise: repo köküne göre göreli yol
- Hedefsiz kontrollerse (ssl_expiry gibi): boş string

Her taramada:

```
yeni_bulgular = tara()
for bulgu in yeni_bulgular:
    mevcut = findings.get(dedup_key=bulgu.dedup_key, state IN (pending, open, agency_closed, reopened))
    if mevcut:
        mevcut.last_seen = now
        mevcut.confirm_count += 1
        mevcut.evidence = bulgu.evidence   # kanıt tazelenir
        if mevcut.state == 'pending' and mevcut.confirm_count >= 2:
            mevcut.state = 'open'
    else:
        kapali = findings.get(dedup_key=..., state='verified_closed')
        if kapali:
            kapali.state = 'reopened'
        else:
            yeni kayıt aç
```

Şiddet değişimi yeni kayıt açmaz. SSL 30 günden 7 güne düştüğünde aynı kaydın `severity` ve `bucket` alanı güncellenir.

---

## 10. Öncelik kovaları

Bulgular saklanmaz, sıralanır. Ajans toplam sayıyı her zaman görür.

| Kova | İçerik | Kapasite |
|---|---|---|
| `now` | Tüm kritikler + en yüksek öncelikli orta bulgular | 5-8 madde |
| `next` | Kalan orta öncelikli | sınırsız |
| `archive` | Düşük öncelikli | sınırsız |

Kova ataması her tarama sonunda yeniden hesaplanır:

```python
def assign_buckets(site_findings):
    criticals = [f for f in site_findings if f.severity == 'critical']
    for f in criticals:
        f.bucket = 'now'                      # kritik asla kuyruğa girmez

    slots = max(0, 8 - len(criticals))
    mediums = sorted(
        [f for f in site_findings if f.severity == 'medium'],
        key=lambda f: (-CHECK_WEIGHT[f.check_id], f.first_seen)
    )
    for f in mediums[:slots]:
        f.bucket = 'now'
    for f in mediums[slots:]:
        f.bucket = 'next'

    for f in [f for f in site_findings if f.severity == 'low']:
        f.bucket = 'archive'
```

`CHECK_WEIGHT` konfigürasyondan okunur. Örnek ağırlıklar: `form_action_broken` yüksek (gelir kaybı), `duplicate_meta_desc` düşük.

Bir bulgu `now` kovasında 3 haftadan uzun kalırsa panelde işaretlenir, ama otomatik aşağı düşürülmez.

---

## 11. Doğrulama

Ajans panelde "kapattım" işaretlediğinde:

```
1. finding.state = 'agency_closed'
2. finding.closed_claimed_at = now
3. Doğrulama kuyruğuna iş at (15 dk içinde çalışır)
4. Hedefli tarama: sadece ilgili URL(ler) çekilir, sadece ilgili kontrol koşar
5. Sonuç:
   - temiz  → state = 'verified_closed', verified_at = now
   - kısmen → state = 'open', evidence güncellenir, panele "2 sayfa kaldı" notu
   - hala var → state = 'open', panelde "doğrulanamadı" uyarısı
```

Kısmi kapanış önemli bir durum. `mixed_content` gibi çok hedefli bulgularda `evidence.targets` listesi tutulur, doğrulamada bu liste yeniden değerlendirilir. Liste boşalmadan bulgu kapanmaz.

Hedefli tarama tam tarama politeness kurallarına tabi değildir, ama yine de site başına saniyede 1 istek sınırına uyar.

---

## 12. Rapor üretimi

### Tetikleme

```
billing_day - 6  → taslak oluştur, ajansa bildirim
billing_day - 3  → pencere dolduysa gönder (report_window_h sonrası)
billing_day - 8  → hatırlatma maili: "bu ayın raporunda N madde var"
```

### İçerik seçimi

```python
period = (billing_day - 1 ay, billing_day)

improvements = findings.where(
    site_id=site.id,
    state='verified_closed',
    verified_at__between=period
)

checks = check_runs.aggregate_by_check_id(site_id, period)
# her check_id için: kaç kez koştu, kaçı pass

ongoing = findings.where(
    site_id=site.id,
    state__in=['open', 'reopened'],
    show_as_ongoing=True
)[:3]
```

`ongoing` kısıtları:
- Varsayılan `show_as_ongoing = False`, ajans elle açar
- En fazla 3 madde
- Metin kategori seviyesinde üretilir, `evidence` içeriği kullanılmaz, sayı yazılmaz
- Aynı `dedup_key` 2 ardışık rapordan fazla `ongoing` görünemez, sistem otomatik `False` yapar ve ajansı uyarır

### Metin üretimi

`check_id` başına iki Türkçe şablon tutulur:

```yaml
mixed_content:
  improvement: "Güvensiz içerik uyarısı giderildi"
  ongoing: "Sayfa güvenlik ayarlarında iyileştirme sürüyor"
  check: "Güvenlik uyarısı taraması"
```

`improvement` şablonuna hedef sayısı eklenebilir ("6 sayfada"). `ongoing` şablonuna asla sayı veya teknik detay eklenmez.

### Dondurma

Taslak oluşturulduğunda `reports.payload` alanına tüm maddeler JSON olarak yazılır. Gönderim sırasında canlı veriye bakılmaz. Aksi halde pencere içinde durumu değişen bir bulgu raporu tutarsız hale getirir.

### PDF

Jinja2 ile HTML, WeasyPrint ile PDF. Tek sayfa hedef, taşarsa iki.

Şablon yapısı:
```
Üst bant           → ajans rengi, ajans logosu
Başlık             → "{site.label} — {ay} bakım raporu"
Bölüm 1            → Yapılan iyileştirmeler
Bölüm 2            → Yapılan kontroller
Bölüm 3            → Devam eden çalışmalar (varsa)
Alt bilgi          → ajans adı, iletişim
```

SeeStatus markası PDF'te hiçbir yerde geçmez. Bu white-label ürünün temel kuralı.

### Kontrast otomasyonu

Ajansın marka rengi çok açık olabilir. Üst bantta beyaz metin okunmaz hale gelir.

```python
def relative_luminance(hex_color):
    r, g, b = [int(hex_color[i:i+2], 16) / 255 for i in (1, 3, 5)]
    def lin(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)

def contrast_ratio(c1, c2):
    l1, l2 = relative_luminance(c1), relative_luminance(c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)

def safe_band_color(brand_hex):
    if contrast_ratio(brand_hex, "#FFFFFF") >= 4.5:
        return brand_hex, "#FFFFFF"
    darkened = darken_until(brand_hex, target_ratio=4.5, against="#FFFFFF")
    return darkened, "#FFFFFF"
```

`darken_until` HSL uzayında L değerini adım adım düşürür, hue ve saturation korunur. Ajansın rengi tanınabilir kalır.

Test vektörleri: `#FFD700` (sarı), `#00FF00` (parlak yeşil), `#FFFFFF` (beyaz), `#000000` (siyah).

### Durum ikonları

Renkten bağımsız çalışmalı. Her durum ikon + metin etiketi taşır:
- Tamamlandı: dolu daire içinde tik + "Tamamlandı"
- Devam eden: boş daire + "Devam ediyor"

Rapor renk körlüğü olan bir okuyucuda da doğru okunmalı.

---

## 13. Mail gönderimi

### Altyapı

Varsayılan: SeeStatus'un kendi gönderim altyapısı, `Reply-To` ajansın adresi.

```
From:     "{agency.name}" <no-reply@mail.seestatus.app>
Reply-To: {agency.reply_to_email}
To:       {site.owner_email}
Subject:  {site.label} — {ay} bakım raporu
```

`seestatus.app` ve `mail.seestatus.app` için SPF, DKIM ve DMARC ilk günden kurulur. Yanlış kurulum raporları spam'e düşürür.

Opsiyonel: ajansın kendi domaininden gönderim. Ajansın DNS'inde DKIM kaydı gerektirir. Bu ayrı bir kurulum akışı, faz 3.

### Bounce ve hata yönetimi

Gönderim başarısız olursa `reports.state = 'failed'`, panelde ajansa görünür. Otomatik yeniden deneme 1 saat sonra, 3 kez. Sonrasında elle müdahale gerekir.

Hard bounce alan adresler işaretlenir, tekrar denenmez.

### `.app` uzantısı notu

`seestatus.app` HSTS preload listesinde. Tüm trafik HTTPS zorunlu, sertifika olmadan hiçbir şey açılmaz. Geliştirme ortamında yerel sertifika gerekir.

---

## 14. API yüzeyi

FastAPI, JWT auth, ajans bazlı izolasyon. Her sorgu `agency_id` ile filtrelenir, kiracı sızıntısı test edilir.

```
GET    /api/sites                          site listesi + özet metrikler
POST   /api/sites                          site ekle
POST   /api/sites/bulk                     CSV yükleme
GET    /api/sites/{id}/findings            ?bucket=now|next|archive&state=
POST   /api/findings/{id}/close            ajans kapattığını işaretler
POST   /api/findings/{id}/dismiss          kapsam dışı işaretle
POST   /api/findings/{id}/ongoing          show_as_ongoing toggle
GET    /api/reports                        ?state=draft|sent
GET    /api/reports/{id}                   taslak içeriği
PATCH  /api/reports/{id}                   madde metni düzenle, madde çıkar
POST   /api/reports/{id}/approve           pencereyi kapat, hemen gönder
GET    /api/reports/{id}/pdf               önizleme
GET    /api/settings/branding              logo, renk, reply-to
PUT    /api/settings/branding
```

### Panel metrikleri

Site kartında gösterilecek:
- Açık bulgu sayısı, kova dağılımı
- Son tarama zamanı ve durumu
- **Rapor doluluk skoru**: bu ayın raporuna girecek madde sayısı. Ajansın ihmal ettiği siteleri görünür kılar.

---

## 15. Tasarım tokenları

Panel ve landing için. PDF raporda kullanılmaz.

```css
--ink:      #0F1B2A;   /* taban, başlık, koyu blok */
--amber:    #D97A34;   /* CTA, vurgu, link */
--proof:    #1E7A63;   /* kapandı, doğrulandı */
--paper:    #FAF7F2;   /* landing zemini */
--neutral:  #5C6773;   /* ikincil metin */
--ink-alt:  #1A2B40;   /* ters kontrast bölüm */
--surface:  #E8EDF2;   /* kart arka planı */
--warn:     #B45309;   /* bekliyor */
--danger:   #991B1B;   /* acil bulgu */
```

Kullanım oranı yaklaşık 60 ink/paper, 30 neutral, 10 amber.

`--proof` yeşili sadece doğrulanmış kapanış için. Dekoratif kullanılmaz, yoksa panelde anlamı zayıflar.

Durum göstergeleri renk + ikon + metin üçlüsüyle verilir. Renk tek başına anlam taşımaz.

---

## 16. Konfigürasyon

Koda gömülmeyecekler, hepsi YAML veya DB'den okunur:

- Kontrol katalogu: `check_id`, severity, fp_risk, needs_confirm, ağırlık
- Retry politikaları
- Rapor metin şablonları (Türkçe)
- KVKK desen listeleri (çerez banner, gizlilik politikası, rıza metni)
- WordPress tespit desenleri
- Kova kapasiteleri

Kontrol eklemek kod değişikliği gerektirmemeli. Yeni kontrol = katalog satırı + detector fonksiyonu.

### Detector arayüzü

```python
class Detector(Protocol):
    check_id: str

    async def run(self, ctx: ScanContext) -> CheckResult:
        """
        ctx: site, pages, headers, ssl_info, robots, sitemap
        döner: CheckResult(result='pass'|'fail', findings=[...], detail={...})
        """
```

Her detector bağımsız test edilebilir olmalı. Sabit HTML fixture'ları ile unit test.

---

## 17. Faz planı

### Faz 1 — Tarama çekirdeği

- Crawler: keşif, politeness, sayfa çekme, hata yönetimi
- Detector arayüzü ve kritik + orta kontroller
- Veri modeli ve migration'lar
- Dedup ve durum makinesi
- Retry politikası ve `pending` mekanizması

Bitiş kriteri: tek bir site için haftalık tarama çalışıyor, bulgular DB'de doğru durumda, ikinci tarama yeni kayıt açmıyor.

### Faz 2 — Panel ve doğrulama

- FastAPI, auth, kiracı izolasyonu
- Panel: site listesi, bulgu kovaları, kapatma akışı
- Hedefli doğrulama taraması, kısmi kapanış
- Kova atama algoritması

Bitiş kriteri: ajans bulguyu kapatıyor, sistem doğruluyor, kısmi kapanış panele geri dönüyor.

### Faz 3 — Rapor hattı

- Jinja2 şablonu, WeasyPrint PDF
- Kontrast otomasyonu ve test vektörleri
- Taslak, pencere, otomatik gönderim
- Mail altyapısı, SPF/DKIM/DMARC
- Hatırlatma maili

Bitiş kriteri: bir ajansın 10 sitesi için bir aylık döngü baştan sona hatasız tamamlanıyor.

### Faz 4 — Modüller ve olgunlaşma

- WordPress modülü
- KVKK modülü
- Rapor doluluk skoru
- Düşük öncelikli kontroller
- Ajansın kendi DKIM'i ile gönderim

### Sonraki sürüm kapsamı (şu an yapılmayacak)

- Playwright ile akış testleri (form gönderimi, ödeme, giriş, konsol hataları)
- Repo entegrasyonu ve bulgu-satır eşleştirmesi
- LLM ile rapor metni üretimi

Bunların hiçbiri faz 1-4 tamamlanmadan başlamaz. Playwright bellek ve maliyet açısından ayrı bir altyapı kararı gerektiriyor.

---

## 18. Test kriterleri

**Dedup:** aynı bulgu 4 ardışık taramada 1 kayıt üretmeli, `confirm_count` 4 olmalı.

**Yanlış pozitif:** timeout simülasyonu (ilk istek timeout, retry başarılı) bulgu üretmemeli.

**Yanlış negatif:** gerçekten kapalı site (4 ardışık taramada 5xx) `reachability` bulgusu üretmeli ve `pending` durumunda takılmamalı.

**Durum makinesi:** `verified_closed` olan bulgu sonraki taramada tekrar görülürse `reopened` olmalı, yeni kayıt açılmamalı.

**Rapor izolasyonu:** `open` durumundaki hiçbir bulgu PDF'e girmemeli. Bunu her rapor üretiminde assert et.

**Kontrast:** `#FFD700` marka rengiyle üretilen PDF'te üst bant metni WCAG AA (4.5:1) geçmeli.

**Kiracı izolasyonu:** A ajansının token'ı ile B ajansının site ve bulgularına erişilememeli.

**Dondurma:** taslak oluştuktan sonra bulgu durumu değişse bile gönderilen PDF taslaktaki içeriği taşımalı.

**White-label:** üretilen PDF'in hiçbir yerinde "SeeStatus" geçmemeli. Metin çıkarıp string araması yap.
