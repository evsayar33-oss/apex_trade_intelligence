# APEX veri ve kabul denetimi · 18 Aralık 2026

## Öncelikli bulgular ve kararlar

1. NQ günlük ilk kayıtta 26 yılda 268 satır vardı. Yahoo max yerine açık tarih aralığı iste. Beş geleneksel seriyi tekrar ölç. ETF ve endeksleri ayrı tut. Günlük kapsam yaklaşık iş günlerine dayanır. Vade geçişi ve gerçek seanslar ayrıca doğrulanmalı. [CME](https://www.cmegroup.com/market-data/real-time-and-historical-data.html) ve [ICE](https://www.ice.com/products/219/Brent-Crude-Futures/data) abonelikleri olmadan referansları uygulanabilir kontrat olarak kullanma.
2. [FRED](https://fred.stlouisfed.org/docs/api/fred/series_observations.html) FRED_API_KEY ile önceki takvim gününde bilinen CPIAUCSL, PAYEMS, PCEPI değerlerini sorgular. [ALFRED](https://fred.stlouisfed.org/docs/api/fred/series_vintagedates.html) revizyon günlerini sağlar. Günün içindeki açıklama anı ve ekonomist beklentisi ayrı veridir. Sürpriz hesabı için açıklamadan önce kaydedilmiş medyan ve ilk açıklama gerekir. [BEA](https://www.bea.gov/news/schedule) takvimi tek başına yeterli olmaz.
3. [EIA](https://www.eia.gov/opendata/) EIA_API_KEY ile PET.WCESTUS1.W ticari ABD petrol stoklarının haftalık farkını Brent bağlamında sorgular. Bu fark küresel arzı veya beklenti sürprizini ölçmez. İki anahtarı yalnız GitHub Actions secrets alanına ekle. Gizli değerler çıktıya yazılmaz. Eksik anahtar mevcut ücretsiz akışı durdurmaz.
4. İlk gözlem kaydı sonrası oluşan getirileri kullan. Eksik faktör yalnız ilgili kombinasyonu etkiler. Başlangıçta değişmeyen seriler ve 60 çiftin altı elenir. Saatlik sonuçlar bağımsız makro açıklama sayısı değildir. Model kabulü için olay bazında ayrı ileri doğrulama gerekir.
5. [Coin Metrics](https://docs.coinmetrics.io/getting-started) ücretsiz kapsamı sınırlı. 403 görüldü. Piyasa değeri ve gerçekleşmiş değer aynı dönem için yoksa MVRV boş kalır. [Binance](https://github.com/binance/binance-public-data) spot arşivi 2025 itibarıyla mikrosaniye kullanır. Sağlama toplamı ve zaman aralığı kontrolü korunur.
6. Geri yükleme testi için python -m apex.restore RELEASE.zip cold/index.json YENI_DIZIN çalıştır. Güvenilir indeks gerekir. Her rotasyonda arşiv tekrar indirilip açılır. Gerçek büyük arşiv ve Git depolama temizliği henüz kanıtlanmadı.
7. Swing stop hassasiyetinde önceki çarpan kullanılan mesafeyi değiştirmiyordu. Artık ATR tamponu değişir. Önceki sonuçları yeni kanıt sayma. Aynı parti içinde yinelenen kimlikler atlanır.

## Açık kabul şartları
Tam seans ve kontrat verisi, broker maliyetleri, çoklu çıkışların ileri kaydı, portföy risk bütçesi, geçmiş beklentiler, olay etkisi, bağımsız ileri kanıt, eski sistem eşdeğerliği ve Streamlit oturumu açık. Ayrıntılar [#4](https://github.com/evsayar33-oss/apex_trade_intelligence/issues/4). Araştırma izni emir yetkisi vermez.
