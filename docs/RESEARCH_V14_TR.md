# v1.4 · Açık kapsam düzeltmeleri

## Ücretsiz kaynaklar
- [Coin Metrics resmi günlük CSV arşivi](https://github.com/coinmetrics/data): topluluk API başarısız olduğunda aynı metrik için alternatif erişim. Sadece 7 gün içinde güncellenmiş CapMVRVCur veya CapMrktCurUSD / CapRealUSD kullanılır; ham CSV saklanmaz. CC BY-NC 4.0, ticari kullanım hakkı varsayılmaz. Bu alternatif erişim bağımsız veri sağlayıcısı değildir.
- [Dukascopy Brent CFD](https://www.dukascopy.com/swiss/english/cfd/range-of-markets/cfd-commodities/), [tarihsel arşiv kimliği](https://www.dukascopy-node.app/instrument/brentcmdusd): BRENTCMDUSD ayrı dealer bid referansı. Gerçek ICE kontratı ve spread/tape değildir. Üretim arşiv turunda gerçek erişim sınanır.
- [EIA petrol yayın takvimi](https://www.eia.gov/petroleum/supply/weekly/schedule.php): standart açıklama saati ve resmi tatil istisnaları. [BEA](https://www.bea.gov/news/schedule) ve sonraki yıl sayfası GDP ve PCE için. Eksik takvim global onay vermez.
- [Atlanta Fed GDPNow](https://www.atlantafed.org/research-and-data/data/gdpnow), [FRED GDPNOW](https://fred.stlouisfed.org/series/GDPNOW): önceki günün vintage verisi, model tahmini. Piyasa konsensüsü, sürpriz veya her istatistiğin yayın anındaki beklentisi olarak kullanılamaz.
- FRED/EIA secret değerleri çıktı olarak yazılmaz; gerçek bağlantı durumu latest.json içinde OBSERVED veya hata olarak görünür.

## Araştırma
- Kademeli çıkış (ilk 1R seviyesinde %50, kalan hedef/stop/zaman). Aynı mumda stop öncelikli; limit/breakout giriş mumunda lehe hedef varsayılmaz. Stop bir sonraki mumdan itibaren breakeven yapılabilir. Tarihsel simülatör ve dondurulmuş ileri kayıt aynı simülatörü kullanır. İleri kayıt eksik fiyat aralığını başarısız işlem diye saymaz.
- Pozitif teşhis OOS ve en az 8 işlemli WATCH adayları ayrı gölge araştırma olarak dondurulur. Bu seçim ölçüm içindir, DSR/PBO kabulü değildir. Altı kilitli hücreye kadar rotasyon; 24/7 native kripto dışında ilk gözlem konumu için kesin seans ve fiyat saati doğrulanana kadar ileri mum replay ayrı tutulur.
- Faktör hedefinin başlangıcı faktörün gerçek gözlem zamanından önce olamaz. Artık sonraki iki ardışık tam saat sınırı arasındaki log getiri ölçülür. İlk gözlem sonucu geçerli sayılır; eski test sonuçları otomatik terfi ettirilmez.
- Kullanıcının manuel pozisyonlarına göre toplam stop riski, maliyet, brüt nominal, bütçe aşımı, yönlü korelasyon. Gap kaybı daha büyük olabilir. Emir gönderilmez.
- Kamuya açık snapshot'ta ham mum dizisi saklama kaldırıldı; grafik isteğe bağlı taze sağlayıcıdan alınır.

## Hâlen açık
Gerçek CME/ICE kontrat/yürütme ve lisans, tarihsel piyasa konsensüsü, beklenmeyen haber kapsamı, tamamı 49 hücrede derin arşiv, çoklu seans doğrulaması, tam ölçekli fiziksel arşiv geri yükleme, uzun ileri gözlem ve eski repo eşdeğerliği. Streamlit Community Cloud'da hesap oturumu gerekir. Araştırma ve referans sonuçları al-sat izni değildir.

## v1.4.1
Üretimde gölge replay bekleme sayısı NumPy int64 türündeydi. Kanıt seri hale getirme, yalnız yerel JSON skalerine dönüştürülebilen NumPy türlerini kabul eder; NaN/sonsuzluk yine reddedilir. Gölge bekleme sayısı ayrıca doğrudan int yapılır.
ALFRED output_type=4 ilk açıklama kayıtları ile BTC/ETH günlük native fiyatlarında 1/3/7 günlük ileri pencere teşhisi eklendi. Açıklamanın ABD yerel günü bitmeden bilgi kullanılmaz. Önceki ilk açıklama ile fark alınır; konsensüs sürprizi değildir. Eğitim medyanı sonraki zaman kesitine taşınır. Bu test bağımsız ileri performans ya da işlem onayı değildir.

## v1.5
- temel_islem/macro_expectations.py ve official_releases.py (17adc899dcfb36a30a9e4e321f616027709ad1e0) mantığı: CPI aylık beklentisini Nasdaq takviminde biricik, önceki resmi aylık değerle uyumlu, açıklama öncesi kaydet; resmi BLS embargo, dönem ve gerçekleşen değer eşleşmeden fark hesaplama. Diğer ekonomik beklentiler henüz kapsam dışı.
- global_capital_radar/public_flow_source.py (480ff8f8180230d491b18aa3c64d28c1ee305745) yönteminden Farside Bitcoin/Ethereum ETF toplam akışı: önceki tamamlanmış iş günü, eksiksiz sayısal toplam, yuvarlama toleransı; bağımsız teyit edilmemiş kaynak. [Farside](https://farside.co.uk/btc/).
- [Blockchain.com BTC MVRV](https://www.blockchain.com/explorer/charts/mvrv) tarihli ve yuvarlanmış yayın özeti yalnız kimlik ve tarih doğrulanırsa üçüncü erişim yolu. ETH için aynı kaynak yoktur. Brent CFD önceki ay kohortunu bağımsız tekrar dener; başarısız ay silinmez.
- CME günlük bulletin ve ücretsiz gecikmiş settlement dosyaları [resmi duyuru](https://www.cmegroup.com/notices/clearing/2023/11/Chadv23-352.html), [Daily Bulletin](https://www.cmegroup.com/market-data/daily-bulletin.html). 2027 format değişikliği var. ICE end-of-day CSV aboneliklidir. Gerçek canlı kontrat geçmişi için sınırsız ücretsiz lisans doğrulanmadı. Databento tarihsel kredi sınırlı olup sürekli ücretsiz değildir.
- [LEGACY_PARITY_TR.md](LEGACY_PARITY_TR.md) dokuz eski sistemin kaynak ve işlev ayrımını belgeler. Fiziksel arşivleme yok.

### V1.5.1 üretim sonrası kaynak düzeltmeleri

- Farside başlığı iki satırda yayınlayabiliyor: toplam sütunu ilk satırdan, fon kimliği ikinci satırdan doğrulanır. Eksik/aynı gün/farklı toplam içeren satırlar kabul edilmez. Kaynak: https://farside.co.uk/btc/ ve https://farside.co.uk/eth/.
- Binance vadeli piyasa erişimi HTTP 451 döndürdüğünde aynı sağlayıcıya tekrar istek atılmaz. Ayrı ve halka açık OKX SWAP kaynağı denenir: https://www.okx.com/docs-v5/en/. Fonlama ve açık pozisyon kaynağı, varlık, birim ve gözlem zamanı ayrı tutulur. OKX fonlama kotasyonu kesinleşmiş oran değildir. Farklı borsa faktörleri aynı araştırma serisine birleştirilmez.
- ETH MVRV: Coin Metrics verisinin ücretsiz erişim ve güncellik sorunu sürerse eksik tutulur; üçüncü taraf tarihli ayna şeması doğrulanmadan kabul edilmez.

- Brent arşivinden gerçek baytlar alındı; big-endian hacim dizisi pandas ile uyumsuzdu. Yerel sayısal tipe dönüşüm ve başarısız kohort için otomatik yeniden deneme eklendi.

### V1.6.0 — Arşivleme öncesi üretim ve kanıt güçlendirmeleri

- Zamanlanmış çalışmada 20:08 UTC checkout bağlantı hatası (GitHub HTTP bağlantısı) görüldü; sonraki 20:28 UTC research çalışması başarılı. İlk checkout başarısız olursa ikinci checkout adımı çalışır. GitHub'ın cron gecikmesini veya iş iptalini garantiyle engellemez.
- NQ ve diğer Yahoo günlük/haftalık verilerinde max aralık yetersizse aynı sembolün 10y/5y/2y aralığı denenir; ETF/endeks referansı ayrı kalır. Kripto araştırması için 4 sayfa kapalı bar; haftalık 320–599 bar yalnız tarihsel teşhis, aday kabulü 600 bar kuralından muaf değil.
- Binance arşivinde tam aylık kapsam ve komşu ay boşlukları doğrulanır; Brent dahil başarısız altı aylık kaynak kohortları iki aylık farklı kimlikli alt kohortlarda adil dönüşümlü yeniden denenir. Alt kohort asıl altı aylık açığı kapatmaz.
- Araştırma anlık verisi tekil varlık/zaman dilimi kapsamını açıkça raporlar. Bu sayı veri yeterliliği veya ACCEPT değildir.
- İlk gözlenen kripto planı ve kapanışı için aynı kotasyon para birimli ayrı OKX borsa mumu OHLC karşılaştırılır. Tam örtüşme ve %1 teşhis toleransı şartı; tolerans farklı borsalar arasındaki olağan farkı araştırmak için seçilmiştir, gerçekleşen emir kanıtı değildir. Eksik/uyumsuz gözlem doğrulanmış sayılmaz. 90 gün ve 30 doğrulanmış kapanış + pozitif net sonuç yalnız bağımsız inceleme isteği oluşturur; otomatik onay yok.
- Ücretsiz ETH MVRV ve borsa-lisanslı geleneksel piyasa tape erişimi henüz doğrulanmadı; sahte veri üretilmez.

### V1.6.1 — Zamanlayıcı telafi ve üretim kanıtı
Her iş modu için ayrı gözlem zamanı, gerçek tetikleyici, çalışma kimliği, veri gözlem sonucu ve kanıt makbuzu tutulur. Başarılı workflow fakat eksik veri ayrı PARTIAL olarak kalır. Gerçek cron tetiklemesi geldiğinde önce ana görev, ardından geciken diğer görevler ayrı doğrulanmış state yazımlarıyla telafi edilir. Başarısız veri araştırması daha kısa aralıkta yeniden denenir. GitHub hiç tetikleme yapmazsa bu mekanizma kendi başına runner başlatamaz.
