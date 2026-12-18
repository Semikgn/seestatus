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
    patterns/                # analytics, wordpress, waf, js-render desenleri (sprint 2)
  src/seestatus/
    cli.py
    settings.py
    catalog.py               # checks.yml / scanning.yml yükleyici ve doğrulama
    crawler/                 # keşif, robots, sitemap, politeness, fetch
    detectors/               # her kontrol ayrı dosya
    pipeline/                # tarama → detector → dedup → durum makinesi
    store/                   # SQLAlchemy modelleri, sorgular
    measure/                 # etiketleme export/import, metrikler
    output/                  # JSON + Markdown/HTML bulgu dökümü
  tests/
    fixtures/                # sabit HTML, robots, sitemap örnekleri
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
- [ ] `Detector` protokolü ve `ScanContext` (site, sayfalar, header'lar, SSL bilgisi, robots, sitemap)
- [ ] Detector'ları `config/checks.yml` kataloğuna bağla (yükleyici `catalog.py` hazır, repodan geldi); yeni kontrol = katalog satırı + detector dosyası
- [ ] Katalogda olmayan kontrolleri ekle: `nav_404`, `analytics_present`, `maintenance_mode`, `demo_content`
- [ ] Her detector her taramada `check_runs` satırı yazar (pass/fail/skipped/error)

### Kontroller (landing'deki 6 + kritikler + WordPress)
- [ ] `reachability`: ana sayfa 5xx, bağlantı reddi, DNS (fp_risk high)
- [ ] `ssl_expiry`: kalan gün, 30/14/7 eşikleri (asla `pending` olmaz)
- [ ] `ssl_chain`: eksik intermediate, hostname uyuşmazlığı
- [ ] `accidental_noindex`: robots `Disallow: /` veya meta `noindex`
- [ ] `nav_404`: navigasyondan linkli 404
- [ ] `broken_internal_link`: iç link 404/410
- [ ] `broken_external_link`: dış link 404/410, HEAD sonra GET, domain başına sınır (fp_risk high)
- [ ] `slow_ttfb` / açılış süresi: TTFB ve HTML indirme süresi, geçen taramayla fark (fp_risk high)
- [ ] `analytics_present` **(yeni)**: GA4 `G-`, `gtag.js`, GTM `GTM-`, eski `UA-`; sayfa bazında var/yok, "24/24 sayfa"
- [ ] `missing_title`, `missing_meta_desc`
- [ ] WordPress tespiti (`wp-content`, generator, `/wp-json`) ve `wp_readme_exposed`, `wp_version_leak`, `wp_users_endpoint`, `wp_xmlrpc_open`, `wp_debug_output`
- [ ] Her detector için fixture'lı unit test

### Bulgu yaşam döngüsü
- [ ] `dedup_key = sha256(site_id|check_id|normalized_target)`
- [ ] Durum makinesi: `pending → open → agency_closed → verified_closed → reopened`, ayrıca `dismissed` ve `expired`. `progress.md` kararları: `dismissed` dedup'a dahil (K-07), `agency_closed` yine görülürse `open` (K-08), `resolved_unclaimed` (K-01)
- [ ] `confirm_count`, `last_seen` güncellemesi; şiddet değişince yeni kayıt açılmaz
- [ ] Retry politikası (`config/scanning.yml` → `retry`, `confirm_scans`; karar K-12). Prototipte aralıklar ayarlanabilir; `seestatus recheck` komutu zamanı gelmiş retry'ları koşar
- [ ] Kova ataması (`now` / `next` / `archive`), kritik bulgular hep `now`
- [ ] Sayfa envanteri farkı: önceki taramaya göre yeni ve kaybolan sayfalar

### Sprint 1'den çıkan aday kontroller
- [ ] `maintenance_mode` (kritik aday): sayfaların çoğu aynı `content_hash`'i veriyor ve içerik ince; ya da bilinen bakım eklentisi desenleri
- [ ] `demo_content` (orta aday): sitemap'te veya sayfalarda tema demo içeriği (`hello-world`, `sample-page`, lorem ipsum, `post-format-*`)

### Çıktı
- [ ] `seestatus show <site>`: bulguların kovalara göre Markdown/HTML dökümü
- [ ] JSON export

**Bitti sayılır:** Spec'in test kriterleri geçiyor. Aynı bulgu 4 ardışık taramada tek kayıt kalıyor (`confirm_count=4`). Timeout sonrası başarılı retry bulgu üretmiyor. 4 kez 5xx veren site `pending`'de takılmıyor. `verified_closed` bulgu tekrar görülünce `reopened` oluyor.

---

## Sprint 3: Gerçek sitelerde ilk tur ve ölçüm

**Hedef:** 20-30 gerçek sitede tarama yapıp ilk rakamları çıkarmak.

- [ ] Test listesi: 20-30 site; ağırlık WordPress, birkaç Next.js/Wix/statik. Tercihen bir ajansın gerçek portföyü
- [ ] Etik ve politeness kontrolü: robots uyumu, tanımlayıcı User-Agent, düşük hız
- [ ] Toplu tarama (tur 1)
- [ ] `seestatus label export`: bulguları CSV'ye dök (site, check, hedef, kanıt, `label`, `not`)
- [ ] Elle etiketleme: `tp` (doğru), `fp` (yanlış), `trivial` (doğru ama önemsiz), `important` (iş değeri yüksek)
- [ ] `seestatus label import` ve `seestatus metrics`: tablodaki tüm ölçütleri hesaplayan rapor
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
