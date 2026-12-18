# See Status: Prototip Sprint Planı

Bu plan ürünün **prod** sürümü için değil, **yapılabilirlik ve fayda testi** için. Amaç, tarama motorunun gerçek ajans sitelerinde güvenilir ve işe yarar bulgu üretip üretmediğini rakamla görmek.

Kapsam dışı (prototip bitene kadar): panel, auth, çok kiracılı yapı, Redis/ARQ, cron, Postgres, mail, PDF rapor, landing, erken erişim formu, renk paleti.

Kaynak önceliği: `docs/See Status.md` > `docs/urun-dokumani.md` > `docs/teknik-spec.md`.

**Takip düzeni:** Aktif plan ve ilerleme bu dosyada; her push'tan önce güncellenir. `progress.md` karar günlüğü (K-xx), açık kararlar (A-xx) ve riskler (R-xx) için. `docs/sprint-plan.md` prod planı (S0-S9), prototip "devam" kararı çıkarsa kullanılacak.

---

## Prototipin cevaplayacağı sorular

| # | Soru | Ölçüm |
|---|---|---|
| T1 | `httpx` + `selectolax` gerçek KOBİ sitelerini tarayabiliyor mu? | Taranabilen site oranı, WAF/JS engel oranı |
| T2 | Tarama ne kadar sürüyor? | Site başına süre, sayfa sayısı |
| T3 | Yanlış pozitif oranı ne? | Elle etiketlenmiş bulgularda FP oranı |
| T4 | Ardışık taramalar tutarlı mı? | Kendiliğinden kaybolup geri gelen bulgu oranı |
| F1 | Gerçek bulgu çıkıyor mu? | Bulgu çıkan site oranı |
| F2 | Bulgular iş değeri taşıyor mu? | "Önemli" etiketli bulgu oranı |
| F3 | Ajans boğulur mu? | Site başına bulgu dağılımı (medyan, p90) |

## Başarı ölçütleri

| Ölçüt | Geçer | Kalır |
|---|---|---|
| Taranabilen site oranı | ≥ %85 | < %70 |
| Retry sonrası yanlış pozitif | < %5 | > %15 |
| İş değeri taşıyan bulgu çıkan site oranı | ≥ %40 | < %15 |
| Site başına tarama süresi | < 5 dk | > 15 dk |
| Ardışık taramada tutarsız bulgu | < %3 | > %10 |

Arada kalan sonuçlar "devam, ama şu düzeltilerek" kararı demek.

---

## Teknik kararlar

| Konu | Seçim | Neden |
|---|---|---|
| Dil | Python 3.12 | Spec ile aynı, kod prod'a taşınabilir |
| Paket yönetimi | `venv` + `pip` | `uv` makinede yok; prototip için yeterli |
| HTTP | `httpx` async, HTTP/2, `follow_redirects=False` | Spec |
| Parser | `selectolax` (lexbor motoru) | Spec. 1.0'da eski modest motoru kaldırıldı; `encoding=True` ile windows-1254 de okunuyor |
| CLI | `typer` | |
| Veri | SQLite + SQLAlchemy 2.x | Şema prod'daki Postgres'e taşınabilir |
| Konfigürasyon | YAML + `pyyaml` (`catalog.py`) | Katalog, retry, desenler koda gömülmez |
| Test | `pytest`, `pytest-asyncio`, `respx` | HTTP mock |
| Lint/format | `ruff` | |

### Klasör yapısı

```
seestatus/
  pyproject.toml
  README.md
  sprint.md
  docs/                      # ürün ve teknik dökümanlar
  progress.md                # karar günlüğü, açık kararlar, riskler
  config/
    checks.yml               # kontrol katalogu: severity, fp_risk, confirm_scans, weight, mode
    scanning.yml             # politeness, retry, kova, bulgu ömrü
    patterns.yml             # bakım, demo, analytics, PHP hata, WordPress desenleri
  src/seestatus/
    cli.py
    settings.py
    catalog.py               # checks.yml / scanning.yml yükleyici ve doğrulama
    crawler/                 # keşif, robots, sitemap, politeness, fetch
    detectors/               # base (arayüz, kayıt), site, core, content, wordpress
    lifecycle.py             # dedup, durum makinesi, kovalar, retry
    pipeline/                # tarama → detector → yaşam döngüsü → DB
    store/                   # SQLAlchemy modelleri, sorgular
    output/                  # HTML site sayfası + genel bakış (jinja2), JSON
    measure/                 # etiketleme ve metrikler (sprint 3)
  tests/
                             # sabit HTML'ler test içinde, respx ile sunuluyor
  data/                      # sites.txt, seestatus.db, çıktılar (gitignore)
```

---

## Sprint 1: İskelet ve crawler

**Hedef:** Tek bir siteyi kibarca tarayıp tüm sayfaları DB'ye yazabilmek.

- [x] Repo düzeni: `pyproject.toml`, `venv`, `ruff`, `pytest`, `.gitignore` (`data/`, `.env`)
- [x] Dökümanları `docs/` altına taşı
- [x] `settings.py`: politeness sabitleri (`PER_SITE_DELAY_MS=1000`, `GLOBAL_SITE_CONCURRENCY=3`, `REQUEST_TIMEOUT_S=20`, `MAX_PAGES=200`, `MAX_DEPTH=3`), User-Agent
- [x] DB şeması (spec'teki alt küme): `sites`, `scans`, `pages`, `findings`, `check_runs`
- [x] URL normalizasyonu: origin + path, `utm_*` ve fragment temizliği, statik uzantıları atlama
- [x] `robots.txt` okuma: `Disallow` uyumu, `Crawl-delay`, sitemap referansı
- [x] Sitemap keşfi: `sitemap.xml`, sitemap index, en fazla 200 URL
- [x] Sitemap yoksa ana sayfadan BFS, derinlik ≤ 3, aynı origin
- [x] Fetcher: site başına sıralı istek ve gecikme, global 3 site, TTFB ve indirme süresinin ölçümü, byte sayısı, `content_hash`
- [x] Yönlendirmeleri elle takip etme: zincir ve döngü kaydı
- [x] 429/503 için exponential backoff, 3 deneme, sonra `partial`
- [x] **Engel tespiti (T1 için kritik):** WAF/Cloudflare challenge (`cf-ray` + 403/503 + challenge gövdesi) ve JS ile çizilen site sezgisi (görünür metin çok az, script baskın, `__NEXT_DATA__`/Wix işaretleri). Ayrıca kaydedilir, bulgu sayılmaz
- [x] CLI: `seestatus scan <url>` ve `seestatus batch data/sites.txt`
- [x] Tarama metrikleri: süre, keşfedilen ve çekilen sayfa, hata, engel tipi

**Bitti sayılır:** 3 farklı sitede (WordPress, Next.js, bir küçük statik site) tarama sorunsuz bitiyor, sayfalar ve metrikler DB'de.

**Durum (2026-12-14):** Kod tamam, 43 test geçiyor. Gerçek ağda 2 sitede denendi (statik + WordPress). Next.js sitesiyle deneme eksik.

**Durum (2026-12-18):** Kod `Semikgn/seestatus` reposuna taşındı. Repodaki S0 iskeletinden kontrol katalogu (`config/`, `catalog.py`), karar günlüğü (`progress.md`), CI ve dökümanlar korundu; prod'a ait boş paketler, Docker compose, `.env.example` ve `config.py` kaldırıldı (geçmişte duruyor). 55 test geçiyor (43 crawler + 12 katalog).

Sprint 1'de öğrenilenler:
- "Kısa metin + script = JS kabuğu" sezgisi yanlış pozitif üretti. Artık SPA mount noktası (`#__next`, `#root` vb.) da aranıyor; kısa içerik ayrı sinyal (`thin_content`).
- Ham HTML hash'i nonce yüzünden her sayfada farklıydı. Hash artık görünür metinden hesaplanıyor.
- Denenen WordPress sitesi bakım modundaydı: 215 URL'lik sitemap, 15 sayfanın hepsi aynı bakım sayfası. Sitemap'te tema demo içerikleri de vardı (`hello-world`, lorem ipsum). İkisi de sprint 2'ye aday kontrol.

---

## Sprint 2: Detector'lar, dedup ve durum makinesi

**Hedef:** Taranan sayfalardan bulgu ve kontrol kaydı üretmek, ardışık taramada doğru davranmak.

### Detector altyapısı
- [x] `Detector` arayüzü ve `ScanContext` (site, sayfalar, header'lar, SSL bilgisi, robots, sitemap, fetcher). Kayıt `@detector("check_id")` dekoratörüyle (`detectors/base.py`)
- [x] Detector'lar `config/checks.yml` kataloğuna bağlı; katalogda olup detector'u olmayan kontrol çalışmaz, WordPress modülü sadece WordPress tespit edilen sitede çalışır
- [x] Kataloğa eklenen kontroller: `maintenance_mode` (kritik), `demo_content`, `analytics_missing` (`analytics_present` yerine; bulgu sorunu anlatsın diye). `nav_404` zaten vardı
- [x] Her detector her taramada `check_runs` satırı yazar (pass/fail/skipped/error); bir detector'un çökmesi diğerlerini durdurmaz
- [x] Eşikler `config/scanning.yml` → `thresholds`, desenler `config/patterns.yml` (bakım, demo, analytics, PHP hata, WordPress izleri)

### Kontroller (32 detector; sadece 4 KVKK kontrolü kapsam dışı kaldı)
- [x] `reachability`: ana sayfa 5xx, bağlantı reddi, DNS, timeout. Ana sayfa ağ hatasında tarama içinde 1 kez tekrar denenir
- [x] `ssl_expiry`: 30 günde medium, 14 ve altında critical; süresi geçmiş sertifika da burada
- [x] `ssl_chain`: eksik intermediate, hostname uyuşmazlığı, self-signed (badssl.com test siteleriyle doğrulandı)
- [x] `accidental_noindex`: robots.txt Googlebot'a `Disallow: /`, meta robots veya `X-Robots-Tag` noindex. Sadece bizim botu engelleyen robots bulgu değil, `blocker`
- [x] `nav_404`: menüdeki link 404/410. Crawler artık menü linklerini sitemap'ten önce çekiyor (sayfa limiti dolsa da menü kontrol edilir)
- [x] `broken_internal_link`: iç link 404/410, linkin bulunduğu sayfalarla birlikte; menüdekiler `nav_404`'te
- [x] `broken_external_link`: ayrı bütçe (150 link, host başına 5, host başına 2 sn), HEAD sonra GET; sadece 404/410 ve DNS hatası kırık sayılır. `info` kovasına düşer
- [x] `slow_ttfb`: TTFB > 2000 ms, retry'lı. *Geçen taramayla fark henüz yok*
- [x] `analytics_missing`: GA4, GTM, UA, gtag.js, Yandex, Matomo, Plausible, Vercel, Cloudflare, Clarity, Hotjar. Kapsam her taramada kontrol kaydında ("20/20 sayfa")
- [x] `missing_title`, `missing_meta_desc`, `h1_problem`, `canonical_problem`, `missing_lang`, `missing_alt`, `duplicate_title`, `duplicate_meta_desc`, `mixed_content`, `form_action_broken`, `redirect_chain`, `redirect_loop`, `security_headers`, `sitemap_missing`, `missing_favicon`, `heavy_image`
- [x] WordPress tespiti (`wp-content`/`wp-includes`, generator, `api.w.org`) ve `wp_readme_exposed`, `wp_version_leak`, `wp_users_endpoint`, `wp_xmlrpc_open` (POST atmadan, GET'e verilen 405 metninden), `wp_debug_output`
- [x] Her detector için unit test (respx ile sabit HTML, gerçek crawler'dan geçerek)

### Bulgu yaşam döngüsü (`lifecycle.py`)
- [x] `dedup_key = sha256(site_id|check_id|normalized_target)`
- [x] Durum makinesi: `pending → open → agency_closed → verified_closed → reopened`, `dismissed`, `expired`. Kararlar: `dismissed` dedup'a dahil (K-07), `agency_closed` yine görülürse `open` (K-08), kaybolan `open` bulgu `resolved_unclaimed` (K-01), geri gelirse `open` ve `flap_count` artar
- [x] `confirm_count`, `last_seen`; şiddet değişince aynı kayıt güncellenir (SSL 25 gün → 5 gün)
- [x] Retry (`scanning.yml` → `retry`, `confirm_scans`; K-12). `seestatus recheck [--force]` zamanı gelen retry'ları koşar. Hedefli tekrar kontrolü olan kontroller: reachability, nav_404, slow_ttfb, broken_external_link, wp_debug_output, maintenance_mode
- [x] Kova ataması: kritikler hep `now`, kapasite 8, yaşlandırma (K-03), `info` kovası (K-05), düşükler `archive`
- [x] Sayfa envanteri farkı: önceki taramaya göre yeni ve kaybolan sayfalar (site sayfasında)
- [x] Bir bulgu ancak hedefi o taramada gerçekten kontrol edildiyse "kayboldu" sayılır (sayfa limiti yüzünden çekilmeyen sayfa "düzeldi" sanılmaz)

### Sprint 1'den çıkan aday kontroller
- [x] `maintenance_mode`: ince ana sayfa + bakım deseni, ya da sayfaların %80'i ana sayfayla aynı metin (en az 3 sayfa)
- [x] `demo_content`: sitemap'te/sayfalarda tema demo içeriği (`hello-world`, `sample-page`, `post-format-*`, lorem ipsum); 404 dönen demo sayfası sayılmaz

### Çıktı
- [x] `seestatus show <site>`: site sayfası (kovalar, kanıtlar, onay bekleyenler, geçmiş, sayfa envanteri, yapılan kontroller), tarayıcıda açılır
- [x] `seestatus report`: tüm siteler için genel bakış (`data/out/index.html`). `scan` ve `batch` sonunda otomatik yazılır
- [x] `seestatus export <site>`: JSON

**Bitti sayılır:** Spec'in test kriterleri geçiyor. Aynı bulgu 4 ardışık taramada tek kayıt kalıyor (`confirm_count=4`). Timeout sonrası başarılı retry bulgu üretmiyor. 4 kez 5xx veren site `pending`'de takılmıyor. `verified_closed` bulgu tekrar görülünce `reopened` oluyor.

**Durum (2026-12-18):** Tamamlandı. Bitiş kriterlerinin dördü de testli (`tests/test_lifecycle.py`). Toplam 101 test geçiyor. Gerçek ağda 3 sitede (statik, WordPress, Next.js) iki tur tarandı: her biri 25 sn altında, ikinci turda yeni bulgu 0, kaybolup geri gelen 0, onay bekleyenlerin hepsi onaylandı. Sprint 1'in eksik kalan Next.js denemesi de böylece yapıldı (nextjs.org sunucu tarafında render ediliyor, JS kabuğu sayılmadı; doğru).

Sprint 2'de öğrenilenler:
- **Kritik yanlış pozitif yakalandı:** SSL probu Windows'un sertifika deposunu kullanıyordu, deposunda bir kök sertifika eksikti ve example.com'a "zincir hatalı" (kritik) dedi. Artık httpx ile aynı depo (certifi) kullanılıyor. Bu tür hataların ilk gerçek turda görülmesi prototipin amacı.
- nextjs.org'da `sitemap.xml` 500 dönüyor, robots.txt 404: gerçek bulgu.
- Denenen WordPress sitesinde `readme.html` ve XML-RPC açık; bakım modu ve demo içerik doğru yakalandı.
- Site bakım modundayken diğer içerik bulguları (meta açıklama, aynı açıklama) gürültü oluyor. Sprint 3'te bakım modu varken içerik kontrollerini bastırmak değerlendirilecek.
- example.com gibi "sade ama sağlam" sitelerde canonical, H1 ve meta açıklama bulguları teknik olarak doğru ama değersiz. Sprint 3 etiketlemesinde `trivial` oranı bunu ölçecek.

Prototip kararları (spec'ten sapma, prod'a geçerken `progress.md`'ye işlenmeli):
- Baseline taraması da bulgu kaydeder ama `baseline=true` işaretli (spec §2.4 "baseline bulgu üretmez"). Prototipte ölçüm için ilk turun bulgularına ihtiyacımız var. Prod'da baseline bulgularının ajansa nasıl ve ne zaman gösterileceği açık ürün sorusu.
- `now` kovası kapasitesi bulgu başına değil kontrol başına sayılıyor: "14 sayfada meta açıklama yok" tek iş. Yoksa tek bir kontrol kovayı dolduruyor.
- Yeni durum `discarded`: onay bekleyen aday retry'da ya da sonraki taramada kaybolursa silinmez, işaretlenir. FP filtresinin ne kadar iş yaptığını ölçmek için.
- Boş `form action` ve boş `alt=""` bulgu sayılmıyor: ikisi de HTML'de geçerli kullanım (spec ikisini de sayıyor).
- `heavy_image` sadece sitenin kendi sunucusundaki görsellere HEAD atıyor (CDN'lere kibarlık), en fazla 40 görsel.

---

## Sprint 3: Gerçek sitelerde ilk tur ve ölçüm

**Hedef:** 20-30 gerçek sitede tarama yapıp ilk rakamları çıkarmak.

- [ ] Test listesi: 20-30 site; ağırlık WordPress, birkaç Next.js/Wix/statik. Tercihen bir ajansın gerçek portföyü
- [ ] Etik ve politeness kontrolü: robots uyumu, tanımlayıcı User-Agent, düşük hız
- [ ] Toplu tarama (tur 1)
- [ ] **Etiketleme HTML'den (karar 2026-12-18, CSV yerine):** site sayfasında her bulgunun yanında `doğru / yanlış / önemsiz / önemli` butonları ve not alanı. `seestatus label` küçük bir yerel sunucu açar, tıklamalar doğrudan SQLite'a (`findings.label`, `label_note`) yazılır
- [ ] Elle etiketleme: `tp` (doğru), `fp` (yanlış), `trivial` (doğru ama önemsiz), `important` (iş değeri yüksek)
- [ ] `seestatus metrics`: tablodaki tüm ölçütleri hesaplayan rapor (HTML genel bakışa da eklenir)
- [ ] Bakım modu varken içerik kontrollerini bastırma kararı (Sprint 2 gözlemi)
- [ ] FP kaynaklarını sınıflandır: timeout, WAF, dış link, JS render, parser hatası
- [ ] Hızlı düzeltmeler: en çok FP üreten 2-3 kaynağa yama (eşik, retry, desen)
- [ ] Tur 2 (en az 2 gün sonra): retry ve `pending → open` geçişlerinin gerçek davranışı

**Bitti sayılır:** İlk metrik raporu çıktı; T1, T2, T3, F1, F2, F3 için ilk rakamlar var.

---

## Sprint 4: Tutarlılık, doğrulama ve karar

**Hedef:** Zaman içinde tutarlılığı ölçmek ve devam/dur kararı vermek.

- [ ] Tur 3 ve tur 4 (haftada 1-2): ardışık taramada kaybolup geri gelen bulgu oranı (T4)
- [ ] `seestatus close <finding_id>` + `seestatus verify`: hedefli yeniden tarama, kısmi kapanış (çok hedefli bulgularda `evidence.targets`). Ajans akışının teknik olarak çalıştığını göstermek için
- [ ] Doğrulama testi: birkaç bulguyu gerçekten düzelttirip (ya da düzeldiğini gözleyip) `verified_closed` geçişini gör
- [ ] Atıf sorunu gözlemi: ajans dokunmadan kendiliğinden düzelen bulgu var mı (SSL yenilenmesi, WP güncellemesi)
- [ ] Performans: 50 site için toplam tarama süresi tahmini, tek makine yeter mi
- [ ] (İsteğe bağlı) Fayda görüşmesi: bulgu dökümünü 1-2 ajansa göster, "bunu müşterine anlatır mıydın?" sorusu
- [ ] **Değerlendirme raporu** (`docs/prototip-sonuc.md`): metrikler, FP analizi, engel oranları, öğrenilenler, devam/dur kararı ve prod için değişmesi gerekenler

**Bitti sayılır:** Karar verildi ve gerekçesi yazıldı.

---

## Prototip sonrası (karar "devam" ise, kaba sıra)

Ayrıntıları prototip sonucuna göre yeniden planlanacak.

1. Açık ürün kararları: haftalık mı aylık mı rapor, "Takipte" maddelerinin müşteriye gidip gitmeyeceği, gönderen adresi, "açılış süresi" ifadesi
2. Postgres + Alembic, Redis + ARQ, cron ve jitter
3. FastAPI, JWT, kiracı izolasyonu, panel
4. Rapor hattı: HTML mail + PDF, kontrast otomasyonu, white-label testi, onay penceresi
5. Mail altyapısı: SPF/DKIM/DMARC
6. Landing, erken erişim formu, marka paleti
7. KVKK modülü, düşük öncelikli kontroller, doluluk skoru
