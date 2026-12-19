"""Mobile-first outlook display. Direction colours never encode volatility."""
from html import escape
from datetime import datetime,timezone
import pandas as pd
from .outlook import VERSION,event_context,consensus_context
from .flow_context import asset_view,valid_time
from .dashboard import fmt,number,stamp,label
from .asset_intelligence import asset_factors

DIRECTIONS={"up":("↑ Yükseliş","#5ce1b3"),"down":("↓ Düşüş","#ff8493"),"neutral":("↔ Nötr","#f6cb73"),"unknown":("Belirsiz","#a7b9cd")}
LEVELS={"very_low":"Çok zayıf","low":"Zayıf","normal":"Normal","high":"Güçlü","very_high":"Çok güçlü"}
def esc(x):return escape(str(x),quote=True)
def is_forecast(value):
    return (
        isinstance(value,dict) and
        value.get("version")==VERSION and
        value.get("status")=="RESEARCH_ESTIMATE"
    )


def unavailable_reason(record,frame,now):
    if not record:
        return "Bu vade için gözlem kaydı yok."
    data=record.get("data") or {}
    status=record.get("status")
    if status!="OBSERVED":
        if status=="STALE":
            return "Son piyasa gözlemi eski. Yeni kapanış bekleniyor."
        return "Piyasa kaynağı bu vade için veri sağlayamadı."
    expected="1d" if frame=="1d" else "1h"
    if data.get("frame")!=expected:
        return "Gözlem vadesi seçilen tahmin süresiyle eşleşmiyor."
    view=asset_view(record,expected,now)
    if not view["valid"]:
        return "Son kapanış veya gözlem zamanı güncel değil."
    if frame!="1d" and not valid_time(data.get("last_closed"),now,int(frame[0])/24):
        return "Seçilen tahmin süresi için yeni kapanış bekleniyor."
    forecast=(record.get("outlook") or {}).get(frame) or {}
    if forecast.get("version")!=VERSION:
        return "Günlük / saatlik tahmin kaydı eski veya eksik. Otomatik yenileme bekleniyor."
    status=forecast.get("status")
    if status=="INSUFFICIENT_HISTORY":
        return "Tarihsel fiyat örneği yetersiz."
    if status=="INSUFFICIENT_CONTIGUOUS_HISTORY":
        return "Kesintisiz fiyat geçmişi yetersiz."
    if status=="INSUFFICIENT_OUTCOMES":
        return "Hesaplama için yeterli tamamlanmış fiyat sonucu yok."
    if status=="INVALID_SCALE":
        return "Hareket büyüklüğü güvenilir biçimde ölçeklenemedi."
    return "Bu vade için geçerli tahmin üretilemedi."


def active(record,frame,now):
    underlying="1d" if frame=="1d" else "1h"
    if not asset_view(record,underlying,now)["valid"]:return {}
    f=(record.get("outlook") or {}).get(frame,{})
    if not is_forecast(f):return {}
    # Do not keep showing an already elapsed intraday forecast.
    if frame!="1d" and not valid_time(record.get("data",{}).get("last_closed"),now,int(frame[0])/24):return {}
    return f

def matrix(rows,frame,unavailable=None):
    unavailable=unavailable or {}
    parts=[]
    for asset,f in rows.items():
        if is_forecast(f):
            name,color=DIRECTIONS.get(f.get("direction"),DIRECTIONS["unknown"])
            level=LEVELS.get(f.get("move_level"),"Veri yok")
            direction_evidence = ""
            lower = number(f.get("direction_test_wilson_lower"))
            if lower is not None and f.get("test_n"):
                direction_evidence = f"<small>Test: {int(f.get('test_hits',0))}/{int(f['test_n'])} · Wilson %95 alt sınır: {lower*100:.1f}%</small>"
            elif f.get("direction") in ("unknown","neutral"):
                direction_evidence = "<small>Yön kanıtı yetersiz / zayıf trend</small>"
            move_evidence = (
                f"Medyan {fmt(f.get('median_pct'),2)}% · P80 {fmt(f.get('upper_pct'),2)}% · "
                f"{fmt(f.get('relative'),2)}× normal"
            )
        else:
            name,color=("Tahmin yok","#a7b9cd")
            level="Veri bekleniyor"
            direction_evidence=""
            move_evidence=unavailable.get(asset,"Güncel tahmin kaydı yok.")
        parts.append(f'<tr><th scope="row">{esc(asset)}</th><td><strong style="color:{color}">{esc(name)}</strong>{direction_evidence}</td><td><strong style="color:#b5c8e8">{esc(level)}</strong><small>{esc(move_evidence)}</small></td></tr>')
    return '<table class="apex-matrix" style="font-size:.86rem"><thead><tr><th>Varlık</th><th>Yön hipotezi · tarihsel test</th><th>Hareket gücü · medyan / P80 / normal</th></tr></thead><tbody>'+"".join(parts)+'</tbody></table>'

def render(st,monitor,intel,assets,now,key_prefix="flow"):
    st.subheader("Hareket beklentisi")
    st.caption("Araştırma tahmini · kesin sinyal değil. Yeşil ↑ yükseliş · kırmızı ↓ düşüş · sarı ↔ nötr · gri belirsiz. Mavi ton yalnız hareket büyüklüğü.")
    clocks={"1h":"1 saat","4h":"4 saat","1d":"1 gün / sonraki gözlem"}
    frame_key="outlook_frame" if key_prefix=="flow" else f"{key_prefix}_outlook_frame"
    asset_key="flow_asset" if key_prefix=="flow" else f"{key_prefix}_asset"
    frame=st.radio("Beklenti süresi",list(clocks),format_func=clocks.get,horizontal=True,key=frame_key)
    book=monitor.get("daily" if frame=="1d" else "hourly",{})
    records={a:book.get(a,{}) for a in assets}
    rows={a:active(records[a],frame,now) for a in assets}
    unavailable={a:unavailable_reason(records[a],frame,now) for a in assets if not rows[a]}
    dollar=intel.get("macro",{}).get("DTWEXBGS",{})
    usd=dollar.get("outlook",{}) if frame=="1d" and valid_time(dollar.get("period"),now,7) and valid_time(dollar.get("first_seen_at"),now,2) else {}
    if usd.get("version")!=VERSION or usd.get("status")!="RESEARCH_ESTIMATE":usd={}
    if not is_forecast(usd):
        unavailable["USD"]="USD için seçilen vadede güncel fiyat tahmini bulunmuyor."
        usd={}
    rows={"USD":usd,**rows}
    st.markdown(matrix(rows,frame,unavailable),unsafe_allow_html=True)
    st.caption("Yön hipotezi ve hareket gücü ayrı ölçülür. Yönün Wilson alt sınırı tarihsel test güven aralığıdır; ileri başarı olasılığı değildir. Hareket gücü medyan mutlak hareket, P80 üst aralığı ve tarihsel normal katsayısını gösterir. USD: günlük geniş dolar endeksi, gecikmeli referans; 1h/4h yok.")
    asset=st.selectbox("Analiz edilecek varlık",list(rows),key=asset_key)
    f=rows[asset];record=records.get(asset,{})
    st.subheader(asset+" · Beklentinin nedenleri")
    if is_forecast(f):
        name,_=DIRECTIONS.get(f.get("direction"),DIRECTIONS["unknown"])
        st.write(f"**{name} · {LEVELS.get(f.get('move_level'),'—')} hareket.** Tahmini mutlak fark: %{fmt(f['median_pct'],2)}; normal hareketin {fmt(f['relative'],2)} katı.")
        st.write(f"Referans aralığı: **{fmt(f['lower_price'])} – {fmt(f['upper_price'])}**. Tarihsel ölçeklenmiş mutlak hareketin 80. yüzdelik örneği; kapsama garantisi yok.")
        st.caption("Başlangıç: "+str(f.get("anchor"))+" · "+str(f["n"])+" geçmiş sonuç · bağımsız ileri doğrulama yok.")
        if f["direction"]=="unknown":st.info("Yön için tarihsel eğitim ve ayrılmış testte yeterli tutarlı kanıt yok. Hareket büyüklüğü yön belirtmez.")
        elif f["direction"]=="neutral":st.info("Son beş getirinin trendi zayıf. Fiyatın yatay kalacağı garanti değil.")
        else:st.write(f"Yön hipotezi geçmişte benzer trend durumunda eğitim ve ayrılmış testte aynı yönde desteklendi ({f['test_hits']}/{f['test_n']} test sonucu). Canlı ileri başarı değildir.")
        with st.expander("Tahminin tarihsel kontrolü"):
            st.write(f"Büyüklük testi: {f.get('magnitude_test_n','—')} sonuç. Ölçekli model MAE: {fmt(f.get('magnitude_mae'),5)} · sabit medyan MAE: {fmt(f.get('baseline_mae'),5)}.")
            st.caption("Ayrılmış geçmiş test; daha düşük hata daha iyi. Gerçek ileri test ve aralık kapsama doğrulaması henüz yok.")
    else:st.info(unavailable.get(asset,"Güncel ve yeterli tahmin verisi bulunmuyor.")+" Eksik veri nötr piyasa değildir.")
    hours={"1h":1,"4h":4,"1d":24}[frame]
    events=event_context(intel,asset,now,hours)
    st.markdown("**Hareketi değiştirebilecek ekonomik olaylar**")
    if events:
        for e in events[:8]:st.write(f"• {e['event']} · {stamp(e['release_at'])} · {e['basis']}")
    else:st.write("Seçilen sürede kayıtlı yaklaşan açıklama yok. Takvim eksik olabilir; düşük risk anlamına gelmez.")
    st.caption("Olaylar ayrı risk uyarısıdır; fiyat aralığına doğrulanmamış etki katsayısı eklenmez.")
    cons=consensus_context(intel,now)
    if cons:
        for c in cons:st.write(f"CPI aylık beklenti: %{c['expected']} · önceki %{c['previous']} · {stamp(c['release_at'])}. Sapma ancak açıklama sonrası bilinir.")
    else:st.caption("Kilitlenmiş doğrulanmış CPI beklentisi yok.")
    surprise=(intel.get("consensus") or {}).get("last_surprise") or {}
    if valid_time(surprise.get("resolved_at"),now,2) and number(surprise.get("difference")) is not None:
        st.write("Son doğrulanmış CPI sapması: "+fmt(surprise["difference"],2)+" yüzde puan. Pozitif sapma daha yüksek enflasyon; faiz/dolar tepkisi koşullara bağlıdır.")
    if asset!="USD":
        from .flow_context import asset_macro_comment,flow_rows
        st.write(asset_macro_comment(intel.get("macro",{}),asset,now))
        with st.expander("Akış, rejim ve kaynak ayrıntıları"):
            from .flow_ui import interpretation_cards
            view=asset_view(record,"1d" if frame=="1d" else "1h",now)
            st.write("Gerçekleşen rejim: "+label(view["regime"])+" · oynaklık yüzdeliği: "+fmt(view["stress"],0))
            st.caption("Stres geçmiş dalgalanma derecesidir, yön veya gelecek hareket olasılığı değildir.")
            d=view["data"]
            st.caption(str(d.get("instrument","—"))+" · "+str(d.get("provider","—"))+" · "+stamp(d.get("last_closed")))
            st.markdown(interpretation_cards(flow_rows(intel,asset,now)),unsafe_allow_html=True)
    else:st.caption("USD kaynağı: FRED DTWEXBGS · "+str(dollar.get("period","—"))+" · güncel vintage; işlem kotasyonu değil.")
    st.subheader(asset+" · Varlığa özel faktör ve likidite kanıtı")
    factor_rows=asset_factors(intel,asset,now,record if asset!="USD" else None)
    if factor_rows:
        st.dataframe(pd.DataFrame([{"Faktör":x["factor"],"Gözlem":x["observation"],
            "Değişim / kapsam":x["change"],"Tarih":x["period"],"Durum":x["status"],
            "Yorum":x["interpretation"],"Kaynak":x.get("source")} for x in factor_rows]),
            hide_index=True,use_container_width=True,
            column_config={"Kaynak":st.column_config.LinkColumn("Kaynak",display_text="Aç")})
    else:
        st.info("Bu varlık için taze ve doğrulanabilir ek faktör kaydı bulunmuyor. Likidite derinliği veya emir defteri verisi yoksa tahmin edilmez.")
    st.caption("Likidite kapsamı: spread, emir defteri derinliği, alış-satış dengesizliği, işlem hacmi ve tahmini slippage yalnız kaynakta gerçekten ölçülmüşse gösterilir. ETF akışları varlık vekilidir; emir defteri likiditesi değildir.")
    sibling = (intel.get("sibling_sources") or {}).get("sources") or {}
    source_labels = {
        "global_capital_rotation": "Global Capital Radar ETF akışları",
        "global_capital_usd": "Global Capital Radar makro likidite",
        "quant_superlab_usd": "Quant Superlab faiz / USD bağlamı",
    }
    source_status = []
    needs_attention = []
    for key, title in source_labels.items():
        item = sibling.get(key) or {}
        state = item.get("status", "UNAVAILABLE")
        data = item.get("data") or {}
        seen = data.get("observed_at") or "tarih yok"
        source_status.append(f"{title}: {state} · {seen}")
        if state in ("UNAVAILABLE", "STALE_CACHE"):
            needs_attention.append(title)
    if source_status:
        st.caption("Harici araştırma kaynakları · " + " | ".join(source_status))
    if needs_attention:
        st.warning("Harici kaynak yenilemesi tamamlanmadı: " + ", ".join(needs_attention) + ". Eski veri yeni gözlem gibi kullanılmaz.")
    return asset
