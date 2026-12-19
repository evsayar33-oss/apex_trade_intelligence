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

### Planned macro release observation (v1)
Market schedule runs register upcoming official BLS/BEA/EIA events; the first valid 1h
close observed in the 45 minutes before a scheduled release is frozen. The first
and fourth hour-bar closes strictly after the planned release are measured only on
the same asset/instrument/provider/kind/frame, exact uninterrupted hour grid,
unchanged baseline and within a fixed three-hour observation grace. Manual/push
runs and past event replay cannot register observations. Missing/revised prices,
schedule gaps, overlaps and closed sessions are not treated as zero returns.
FOMC's indicative clock is excluded from measurement, but can flag overlaps.
These are **planned** release windows, not confirmed actual release instants,
abnormal returns, causal estimates, signals, or strategy forward tests. Other
unobserved/unscheduled news can confound results. Each cohort keeps at most 60
distinct UTC event days and requires 30 before descriptive median/P10/P90 display;
these are not significance thresholds. Coverage counts refer only to registered
events, not all macro releases. Reference instruments remain reference data.
Immutable lock/settlement receipts retain full prices and run IDs. No extra API
calls/secrets, no optimizer or acceptance changes.

Factor comparisons now purge any training outcome whose observation time is
not strictly earlier than the evaluated feature observation. At most 64
preexisting exploratory combinations per exact source are attempted; these are
unadjusted multiple comparisons, not validated rankings or permission signals.

Methodological references: [Federal Reserve IFDP 1371](https://doi.org/10.17016/IFDP.2023.1371),
[MacKinlay (1997)](https://ideas.repec.org/a/aea/jeclit/v35y1997i1p13-39.html),
[ALFRED real-time periods](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html),
[Bailey and López de Prado (2014)](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2460551).
