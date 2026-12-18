# APEX Trade Intelligence
BTC · ETH · NQ · SPX · BRENT · XAU · XAG | ücretsiz öncelikli araştırma ve manuel karar desteği.

**RESEARCH ONLY. Broker emri yok. Kanıt bulunmadan işlem onayı yok.**

## Kurulum ve kullanım
- [Actions](../../actions) → APEX autonomous operation: market 15 dakika, research 4 saat, archive günde iki kez. GitHub gecikmeleri mümkündür.
- [Durum dalı](../../tree/state) ilk başarılı çalıştırmada oluşur. Son görünüm: latest.json, research.json, archive_latest.json.
- Streamlit: https://share.streamlit.io → Create app → bu repo → main → app.py. Sunucu kimlik doğrulaması gerekirse kullanıcının hesabı gereklidir. Streamlit ağır araştırma yapmaz.
- Lokal: `pip install -r requirements.txt`; `python -m unittest discover -s tests -v`; `streamlit run app.py`.
- Kapsam ve sınırlar: [docs/SCOPE.md](docs/SCOPE.md). Kaynak kodu SHA'ları: [apex/vendor/SOURCES.json](apex/vendor/SOURCES.json).

## Kapasite
- Standart public Actions; job timeout 18 dk; tek yazıcı; 72 HTTP isteği/çalışma, kaynak bazlı 403/429 bekleme; 20.000 bar/segment; 3 hücre × 48 aday/tur, 49 varlık/vade hücresi.
- Ham tarihsel arşiv Git'e yazılmaz. Content-addressed gzip kanıtlar; 24 MiB üzerinde soğuk release arşivleme, indirme sonrası her dosya hash doğrulaması; 96 MiB sıcak sınır. 768 MiB tahmini repo boyutu koruması. Mutlak sınırda veri silmeden durur. Release sayısı ve indeks de sınırlıdır; sonsuz ücretsiz kapasite iddia edilmez.
- State branch yalnız mutable snapshot; explicit git force-with-lease, eski kaynak kodu korunur; immutable kanıtlar snapshot veya doğrulanmış archive release içindedir. Yedek arşiv varlığı ve provider koşulları izlenmelidir.
- İsteğe bağlı Telegram için repo secrets: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID. Rutin mesaj yok.
- Veri eksiği sinyal değildir. Eksik/delayed proxy, event takvimi doğrulanmadı veya bağımsız onay yoksa WAIT.
