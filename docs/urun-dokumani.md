# SeeStatus

Butik web ajanslarına satılan, white-label site bakım ve raporlama aracı.

Domain: `seestatus.app`
Durum: tasarım tamam, kod yok, müşteri yok.

---

## 1. Ürün ne yapıyor

Ajansın müşteri sitelerini düzenli tarıyor. Bulduğu sorunları ajansın paneline iş listesi olarak düşürüyor. Ajans işi yapınca, yapılan işi ajansın logosuyla hazırlanmış bir raporla KOBİ'ye gönderiyor.

Sattığımız şey tarama değil. Tarama araçları bedava ve her yerde. Sattığımız şey, ajansın kestiği bakım faturasının karşılığının görünür olması.

## 2. Kimin sorunu

Butik ajans KOBİ'ye ayda 4.000 ila 5.000 TL bakım faturası kesiyor. KOBİ o ay ne yapıldığını görmüyor. İlk sıkışıklıkta bakım kalemini kesiyor, çünkü karşılığını göremediği tek gider o.

Ajans da haklı olarak şunu yaşıyor: iş gerçekten yapılıyor ama anlatılmıyor. Anlatmak için ayrıca zaman ayırmak gerekiyor, kimse ayırmıyor.

SeeStatus bu anlatma işini otomatikleştiriyor.

## 3. Üç aktör

**SeeStatus:** tarar, bulgu üretir, doğrular, rapor hazırlar.
**Ajans (müşterimiz):** bulguları alır, işi yapar, raporu onaylar. Ödeyen taraf.
**KOBİ (ajansın müşterisi):** sadece aylık raporu görür. SeeStatus'un varlığından haberi yok.

Ajansa satıyoruz. KOBİ'ye hiçbir zaman doğrudan temas etmiyoruz.

## 4. Değişmez kurallar

Bunlar ürünün omurgası. Bir tanesini bozarsak ürün churn makinesine dönüyor.

**Açık bulgu KOBİ'ye gitmez.** Sadece kapanmış bulgular ve yapılan kontroller gider. Sistem ajansı müşterisi karşısında asla zor durumda bırakmaz. İfşa edecek veri o rapora hiç girmez.

**Ajansın kapattığı her bulgu doğrulanır.** Beyan yetmez. Hedefli yeniden tarama yapılır, gerçekten düzeldiği görülür, sonra rapora girer. Doğrulanmamış bir madde rapora girerse bir gün yanlış bilgi göndeririz ve güven biter.

**Onay engelleyici olamaz.** Rapor taslağı ajansa gider, 72 saat açık kalır, ajans dokunmazsa otomatik gönderilir. Sessizlik onay sayılır. Zorunlu onay koyarsak ajans üç hafta sonra onaylamayı bırakır ve ürün ölür.

**Yanlış pozitif panele düşmez.** Ajans üç kez boşuna kontrol ederse paneli ciddiye almayı bırakır.

**Boş ay diye bir şey yok.** Düzeltme sıfır olsa bile rapor dolu. Yapılan kontroller raporun gövdesini oluşturur.

**Rapor faturadan önce gider.** Fatura tarihinden iki üç gün önce. Sonra giderse işe yaramaz.

## 5. Aylık döngü

**Kurulum.** Ajans site listesini, logosunu ve marka rengini yükler. Sistem her site için sessiz bir baseline taraması yapar. Bu tarama kimseye bildirilmez, sadece karşılaştırmanın sıfır noktasıdır. Baseline'ı bulgu olarak dökersek ajans ilk gün altmış maddelik bir liste görür ve paneli bir daha açmaz.

**Haftalık tarama.** Cron pazartesi gecesi çalışır. Kuyruk siteleri dağıtır, site başına saniyede bir istek, aynı anda üç site.

**Bulgular panele düşer.** Yanlış pozitif filtresinden geçenler, öncelik kovalarına ayrılmış halde.

**Ajans çalışır, kapattığını işaretler.**

**Sistem doğrular.** Kapatılan her madde için hedefli tarama. Yarım kapanmışsa panele geri döner.

**Rapor öncesi hatırlatma.** Rapor gününden beş gün önce ajansa mail: bu ayın raporunda şu kadar madde var, şu bulguları da kapatırsan şu kadar olur.

**Taslak hazırlanır.** Ajansın logosu ve rengiyle. 72 saatlik pencere açılır.

**Rapor gider.** Reply-to ajansın adresi, PDF ekli.

## 6. Tarama katalogu

`httpx` ve `selectolax` JavaScript çalıştırmıyor. Lighthouse tarzı performans skoru, JS ile render edilen içerik ve Core Web Vitals bu stack'te yapılamaz. Söz verilmez.

### Kritik (anında bildirim, kuyruğa girmez)

| Kontrol | Tespit |
|---|---|
| Erişim | 5xx, bağlantı reddi, DNS çözülmüyor |
| SSL süresi | 30 / 14 / 7 gün eşikleri |
| SSL zinciri | Eksik intermediate, hostname uyuşmazlığı |
| Kazara noindex | robots.txt Disallow, meta noindex |
| Menüde 404 | Navigasyondan linkli kırık sayfa |

Kazara noindex tek başına aboneliği hak ettiriyor. Ajanslar staging'den canlıya geçerken bunu sürekli unutuyor, site aramadan siliniyor, aylarca kimse görmüyor.

### Orta (haftalık tura girer)

Kırık iç linkler. Kırık dış linkler, ayrı tutulur çünkü ajansın kontrolünde değil. Mixed content. Yönlendirme zinciri ve döngü. Eksik title ve meta description. Çoklu veya eksik h1. Canonical sorunları. Eksik veya kırık sitemap. Boş form action. Güvenlik başlıkları. TTFB iki saniye üstü. Sayfa ağırlığı üç megabayt üstü.

### Düşük (arşiv)

Alt etiketi eksik görseller. html lang yok. Favicon yok. Tekrar eden title ve description. Sorunlu URL yapısı.

### WordPress modülü

readme.html erişilebilir. Generator meta'da versiyon. `/wp-json/wp/v2/users` açık. xmlrpc.php açık. Sayfada debug çıktısı.

Butik ajans portföyünün büyük kısmı WordPress. Bu modül ajansa "bu araç benim işimi biliyor" hissi veriyor.

### KVKK modülü

Çerez bildirimi. Gizlilik politikası sayfası ve linki. Künye ve iletişim bilgisi. Formda açık rıza metni.

Yabancı rakiplerin hiçbiri buna bakmıyor. KOBİ'nin gerçek riski ve ajansın satabileceği ek iş. Raporda "KVKK uyum kontrolü yapıldı" satırı, teknik maddelerin hepsinden daha ağır basıyor.

### Kontrol kaydı

Her kategori iki çıktı üretir: bulgu ve kontrol kaydı. Bulgu yoksa kontrol kaydı kalır. Temiz bir sitede bile yirmiden fazla kontrol satırı çıkar. KOBİ raporunun gövdesi bu.

## 7. Bulgu yönetimi

### Yanlış pozitif ile boğulma farklı şeyler

**Yanlış pozitif:** sorun yok ama sistem var diyor. Doğruluk sorunu. Sayfa gece yükünde timeout verdi, aslında çalışıyor. Çözümü retry.

**Boğulma:** sorunlar gerçek ama sayı çok. Miktar sorunu. Yetmiş doğru bulgu, ajans paneli kapatıyor. Çözümü önceliklendirme ve dedup.

Panele düşen her madde ikisinden de geçmiş olmalı: gerçek ve şu an gösterilmeye değer.

### Retry politikası

Yanlış pozitif riski yüksek olanlar: erişim hataları, TTFB, dış linkler, WAF korumalı siteler. Bunlara retry uygulanır ve retry zaman aralıklı olur, otuz saniye değil iki saat sonra.

Düşük riskliler tek taramada kesin: title, alt, canonical. HTML'de ya var ya yok.

Filtreyi fazla sıkmak yanlış negatif üretir. Site gerçekten iki gündür kapalıdır, sistem geçici der, KOBİ'ye "her şey yolunda" gider. Bu daha kötü. Arka arkaya iki taramada görülen bulgu asla elenmez.

Hedef: panele düşen bulgularda yanlış pozitif oranı yüzde beşin altı.

### Öncelik kovaları

Bulguları saklamıyoruz, sıraya koyuyoruz. Ajansa ilk gün toplam sayı gösterilir. Panelde hepsi görünür, üç kovada:

**Şimdi:** beş ila sekiz madde, kritikler.
**Sırada:** orta öncelik, haftalık ritimle Şimdi'ye taşınır.
**Arşiv:** düşük öncelik, ajans isterse açar.

Kritik bulgu asla kuyruğa girmez. SSL beş gün sonra doluyorsa o gün gider.

Bulguyu bilerek geciktirip "kademeli tarama yapıyoruz" demek yanlış. Ajans bir siteyi kendi aracından geçirir, üç hafta sonra söyleyeceğimizi on dakikada görür, güven biter. Doğru çerçeve gizlemek değil önceliklendirmek.

### Dedup

Anahtar: site, bulgu tipi ve hedef URL. Cron her hafta aynı bulguyu yeniden üretir. Açık kayda `last_seen` güncellenir, yeni kayıt açılmaz. Dedup olmazsa panel iki ayda çöplüğe döner.

## 8. KOBİ raporu

Üç bölüm:

**Yapılan iyileştirmeler.** Doğrulanmış kapanışlar.

**Yapılan kontroller.** Kaç sayfa tarandı, hangi kontroller kaç kez çalıştı, sonuçları ne.

**Devam eden çalışmalar.** Varsayılan kapalı. Ajans tek tek işaretleyerek ekler. Sayı ve teknik detay yok, kategori seviyesinde. En fazla iki üç madde. Aynı madde iki aydan uzun süre devam ediyor görünürse sistem ajansı uyarır ve madde otomatik düşer.

Bu son bölüm dikkatli kullanılmazsa ters teper. Ham bulgu metni olduğu gibi geçerse KOBİ raporu başka bir ajansa gösterir ve "bunlar yirmi dakikalık iş" cevabını alır.

### Şablon kuralları

Gövde nötr: siyah gri metin, beyaz zemin, ince gri çizgiler. Ajans rengi sadece üst bantta, bölüm başlıklarında, tablo başlık satırında ve ikonlarda.

Ajans rengi çok açıksa otomatik koyulaştırılır. Kontrast kontrolü kodla yapılır, yoksa okunmayan rapor gider. Beta'nın rengi sarı olduğunda ne olacağı test edilmeli.

Durum ikonları renkten bağımsız çalışır. Renk körlüğü kullanıcı kitlemizde yaygın ve rapor KOBİ'ye gidiyor.

## 9. Panel

Ajansın gördüğü yüzey. Burada SeeStatus'un kendi markası var.

İçerik: site listesi, üç kovalı bulgu görünümü, kapatma işaretleme, doğrulama durumu, rapor taslağı ve onay penceresi.

**Rapor doluluk skoru.** Site bazında. Ajans on sitenin hepsine aynı ilgiyi göstermiyor, üç dördünde bulgular hiç kapanmıyor, o raporlar zayıf kalıyor. Panelde bunu göstermek ajansı ihmal ettiği siteleri kapatmaya itiyor.

## 10. Marka

İsim: SeeStatus. Ürünün yaptığı işi anlatıyor, kategori kelimesi taşımıyor.

### Renkler

| Rol | Hex | Kullanım |
|---|---|---|
| Mürekkep | `#0F1B2A` | Taban, logo, koyu blok |
| Amber | `#D97A34` | CTA, logo vurgu, link |
| Kanıt yeşili | `#1E7A63` | Kapandı, doğrulandı |
| Kağıt | `#FAF7F2` | Landing zemini |
| Nötr | `#5C6773` | İkincil metin |
| Koyu blok | `#1A2B40` | Ters kontrast bölümler |
| Açık zemin | `#E8EDF2` | Kart arka planı |
| Uyarı | `#B45309` | Bekliyor |
| Kritik | `#991B1B` | Acil bulgu |

Kullanım oranı yaklaşık 60 mürekkep ve kağıt, 30 nötr, 10 amber. Amber cömertçe kullanılırsa ucuzluyor.

Yeşil sadece kanıt için. Landing'de dekoratif yeşil kutu koyarsak panelde o rengin anlamı zayıflıyor.

Kaçınılacaklar: mavi mor gradyan, neon teal, siyah sarı. İlki jenerik, ikincisi uptime monitoring kategorisi, üçüncüsü güvenlik çağrışımı.

### Logo

Wordmark yeterli. `See` amber, `Status` mürekkep. İsim zaten iki parçalı, renk ayrımı doğal.

Geometrik sans kullanılacak. Yuvarlak hatlı fontlar konumlandırmayı yumuşatıyor.

Göz ikonu kullanılmayacak. Klişe ve "gözetliyorum" mesajı veriyor, konumlandırmaya ters.

### White-label sınırı

Landing ve panel SeeStatus markası. KOBİ raporu tamamen ajansın markası. KOBİ raporunda SeeStatus'un adı, logosu veya rengi geçmez.

## 11. Teknik mimari

### 1.0

Tarama: `httpx` asenkron client, `selectolax` parser, derinlik üç.
Kuyruk: Redis ve ARQ. Politeness throttling.
Rapor: Jinja2 ve WeasyPrint.
Mail: kendi altyapımızdan, reply-to ajansın adresi. DKIM opsiyonel ve ücretli.

`seestatus.app` için SPF, DKIM ve DMARC ilk günden doğru kurulacak. Yanlış kurulum raporları spam'e düşürür ve ürünün ilk izlenimi mahvolur.

`.app` uzantısı HSTS preload listesinde. Tüm trafik HTTPS olmak zorunda, sertifika olmadan site hiç açılmıyor.

### 2.0 için düşünülenler

Playwright akış testleri. Repo entegrasyonu. LLM ifade katmanı. Detayları aşağıda.

## 12. Sürüm planı

Bu numaralar iç kullanım. Landing'de paket isimleri görünür, sürüm numarası değil.

### 1.0

Tarama motoru, yanlış pozitif filtresi, dedup, öncelik kovaları, panel, doğrulama, KOBİ raporu, mail gönderimi.

Bitiş kriteri: bir ajansın on sitesi bir ay boyunca sorunsuz döngü tamamlıyor.

### 1.1.x

Rapor doluluk skoru. Hatırlatma otomasyonu. WordPress modülü. KVKK modülü. Şablon kontrast otomasyonu. Panel iyileştirmeleri.

### 1.2.x

Site limiti kademeleri. Ajans kendi şablonunu düzenleyebiliyor. DKIM kurulum akışı. Rapor arşivi.

### 2.0

**Playwright akış testleri.** Şu an göremediğimiz şeyleri açıyor: form gerçekten mail gönderiyor mu, sepet çalışıyor mu, giriş yapılabiliyor mu, konsolda hata var mı. "İletişim formunuz on bir gündür çalışmıyor" bulgusu, alt etiketi eksikliğinden elli kat değerli. Ajans bunu duyduğu an fiyatı sorgulamayı bırakıyor.

Pahalı olduğu için üst pakete girer. Headless Chromium tarama başına yarım gigabayt bellek ve bir dakikadan uzun süre demek. Maliyet hesaplanmadan fiyatlanmaz.

**Repo teşhisi.** Ajans read-only repo erişimi verir. Sitedeki bulgu repodaki satırla eşleştirilir. "Altı sayfada mixed content" yerine "`components/Hero.tsx:42`'de http ile gömülü img, şu altı route'a düşüyor".

Bu ajansı hızlandırıyor, işini elinden almıyor. Kırk dakikalık iş dört dakikaya iniyor.

**Düzeltme yapılmayacak.** Sadece teşhis ve en fazla draft PR. Kodu biz düzeltirsek ajansın faturalayacak işi kalmıyor ve ürün kendi müşterisini yiyor. İki sonuçtan biri oluyor: ajans fark edip iptal ediyor, ya da KOBİ fark edip ajansı devre dışı bırakıyor ve otuz ajans yerine üç yüz KOBİ'ye destek verir hale geliyoruz.

Draft PR kapsamı dar: alt etiketi, http'den https'e, canonical, meta, security header. Mantık kodu, veritabanı ve ödeme akışı kapsam dışı.

**LLM ifade katmanı.** Bulgu listesi deterministik kalır, LLM sadece teknik maddeyi KOBİ diline çevirir. Yeni bilgi üretmez. Prompt'ta "sana verilmeyen hiçbir bulgu ekleme" kısıtı ve çıktı doğrulaması olur. Uydurulmuş tek bir bulgu ajansı müşterisi karşısında yakar.

### Paketleme

| Paket | İçerik |
|---|---|
| Temel | HTML tarama, bulgu, doğrulama, KOBİ raporu |
| Pro | Playwright akış testleri, konsol ve network hataları |
| Ajans+ | Repo teşhisi, secret tarama, draft PR |

## 13. Repo erişiminin getirdiği yükler

2.0 öncesi çözülmesi gerekenler.

**Sorumluluk.** Patch production'ı bozarsa kim öder. Sözleşmede net olmalı: öneri sunulur, uygulama ajansın sorumluluğundadır. Bu cümle olmadan repo erişimi alınmaz.

**Erişim kapsamı.** Read-only başlanır. Write gerekirse sadece branch açma izni, main'e asla. GitHub App yazılır, PAT istenmez. PAT'i biz saklarız, sızarsa sorumluluk bizde.

**Sızmış anahtar prosedürü.** Anahtar loglanmaz, LLM'e gönderilmez, raporda maskelenir. Sadece dosya ve satır gösterilir.

**Yetki zinciri.** Repo ajansın değil KOBİ'nin olabilir. Ajansın erişim verme yetkisi var mı, sözleşmede netleşmeli.

**Teknik sınır.** Site ve repo eşleştirmesi kolay değil. WordPress'te tema dosyası ile render edilen HTML eşleşmesi kırılgan. Next.js'te build çıktısı ile kaynak eşleşmesi source map gerektiriyor. İlk sürümde sadece WordPress, hepsine söz verilmez.

## 14. Reddedilen fikirler

Buraya not düşülüyor ki aynı tartışma tekrar açılmasın.

**KOBİ'ye doğrudan satış.** Müşterimiz ajans. KOBİ'ye doğrudan gidersek ajansı devre dışı bırakmış oluruz ve destek yükü otuz kattan fazla artar.

**KOBİ raporunu opsiyonel özellik yapmak.** Değerin büyük kısmı o raporda. Opsiyona koyarsak ajansların yarısı eklemez, o ajanslarda fatura haklı çıkmaz, iptal gelir. Çekirdekte kalacak.

**Vibe coder ve solo founder segmenti.** Hype'lanır, ödemez. Aylık bütçesi yok, projesinin ömrü iki üç ay, teknik yeterliliği var ve raporu kendi modeline atıp büyük kısmını bedava alıyor. Ajans farkı şu: ajans bizim ürünümüzle para kazanıyor, 2.750 ödeyip 45.000 fatura kesiyor. Solo founder için biz gider kalemiyiz.

Denenecekse ikinci ürün olarak değil, aynı motora ikinci giriş kapısı olarak. Self-serve, düşük fiyat, sıfır destek. Ajans tarafından para geldikten sonra.

**Kodu biz düzeltelim.** Yukarıda açıklandı.

**Güvenlik konumlandırması.** SSL süresi ve birkaç header bakıyoruz. Pentest, WAF, malware taraması yapmıyoruz. Güvenlik markası kurarsak karşılayamayacağımız beklenti yaratıyoruz.

## 15. Açık kalemler

Bunlar kapatılmadan kod yazmaya başlanmaz.

**Fiyat kademesi.** 2.750 TL on site için. Yirmi beş siteli ajans geldiğinde marj eriyor. Site başına ek ücret ne olacak, üst limit var mı.

**Birim ekonomisi.** Tarama, PDF üretimi, mail ve destek yükü dahil bir ajansın gerçek maliyeti. Kaç ajansta başabaş.

**Operasyonel tavan.** Otuz ajans ve üç yüz site haftalık taramada kaç saat destek üretiyor. Tek kişiyle kaç ajans taşınır.

**GTM.** İlk beş ajans nereden bulunacak. Diyagramda ve bu dokümanda hâlâ yok. En büyük risk mimaride değil burada.

**Playwright maliyeti.** 2.0 fiyatlamasının girdisi.

## 16. Bilinen riskler

**Yanlış pozitif ilk aylarda yüksek olacak.** Simülasyonda filtre öncesi oran yüzde yirmi biri geçti. Her biri panelde ajansın gözüne çöp gibi görünüyor. Timeout eşiğinin site bazında öğrenilmesi gerekebilir.

**Ajansın ilgisi siteler arasında eşit değil.** Bazı raporlar zayıf kalacak. Doluluk skoru bunu görünür kılıyor ama çözmüyor.

**DKIM kurulumu destek yükü üretecek.** Butik ajansların çoğu DNS kaydı ekleyemiyor. Varsayılan olarak kendi altyapımızdan gönderiyoruz, DKIM sadece isteyene ve ücretli.

**Atıf sorunu.** Düzelme ajanstan gelmemiş olabilir. WordPress otomatik güncelledi, hosting SSL'i yeniledi. Sistem farkı görüyor, ajans üstleniyor. Ajansa "bunu siz mi yaptınız" işaretleme imkanı verilmeli, yoksa ilk saçma atıfta sisteme güven kayboluyor.

**Tek kişilik ekip.** Tam zamanlı iş, freelance ortaklık ve başka projeler var. İki ürün paralel yürütülürse ikisi de bitmiyor.
