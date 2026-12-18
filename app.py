"""View-only APEX terminal. No trade submission or broker credentials."""
import json,os
from pathlib import Path
from urllib.request import urlopen,Request
from datetime import datetime,timezone
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from apex.config import ASSETS
from apex.risk import position_size
from apex.data import Budget,fetch

st.set_page_config(page_title="APEX | Trade Intelligence",page_icon="◈",layout="wide")
st.markdown("""<style>
.block-container{padding-top:2rem;max-width:1250px;}
[data-testid=stMetric]{background:#192434;padding:12px;border-radius:10px;}
h1,h2,h3{letter-spacing:-.03em}
</style>""",unsafe_allow_html=True)
BASE="https://raw.githubusercontent.com/evsayar33-oss/apex_trade_intelligence/state"
@st.cache_data(ttl=45,show_spinner=False)
def snapshot(name):
    try:
        with urlopen(Request(BASE+"/"+name,headers={"User-Agent":"APEX terminal"}),timeout=10) as r:
            raw=r.read(2*1024*1024+1)
        if len(raw)>2*1024*1024:raise ValueError("snapshot capacity")
        return json.loads(raw),None
    except Exception as e:return {},type(e).__name__
def fmt(v,digits=3):return "—" if v is None else f"{v:,.{digits}f}" if isinstance(v,(int,float)) else str(v)
data,error=snapshot("latest.json");research,rx=snapshot("research.json")
st.title("APEX Trade Intelligence")
st.caption("BTC · ETH · NQ · SPX · BRENT · XAU · XAG  |  Manuel karar desteği")
st.info("Araştırma ve referans verisi. Otomatik emir yok. Doğrulanmış aday yoksa işlem fırsatı üretilmez.")
if st.button("Verileri yenile"):st.cache_data.clear();st.rerun()
if error:st.warning("Üretim kaydı henüz yok veya okunamıyor: "+error)
age=None
if data.get("observed_at"):
    age=(datetime.now(timezone.utc)-pd.Timestamp(data["observed_at"]).to_pydatetime()).total_seconds()/60
    st.caption(f"Son gözlem: {data['observed_at']} · {age:.0f} dakika önce")
    if age>45:st.error("Gözlem eski — mevcut işlem planları güncel kabul edilemez.")
rows={x["asset"]:x for x in data.get("assets",[])}
cells=research.get("cells",data.get("research",{}).get("cells",{}))
cols=st.columns(3)
cols[0].metric("Veri kapsamı",f"{data.get('health',{}).get('available',0)}/7")
cols[1].metric("Ölçülen strateji denemesi",sum(c.get("measured",0) for c in cells.values()))
cols[2].metric("Bağımsız onay",0)
tab1,tab2,tab3,tab4,tab5,tab6,tab7=st.tabs(["Fırsatlar","Varlık","İşlem yönetimi","Makro / haber","Sermaye akışı","Laboratuvar","Sistem"])
with tab1:
    st.header("Piyasa fırsat merkezi")
    table=[]
    for a in ASSETS:
        r=rows.get(a,{});m=r.get("context",{});d=r.get("decision",{});plan=r.get("plan") or {}
        table.append({"Varlık":a,"Rejim":m.get("regime","—"),"Referans fiyat":m.get("reference_price"),"Araştırma yönü":plan.get("direction","—"),
                      "Karar":"GÜNCEL DEĞİL" if age is not None and age>45 else d.get("status","VERİ BEKLENİYOR"),
                      "Engeller":" · ".join(d.get("blockers",[])),"Kaynak":r.get("data",{}).get("provider","—")})
    st.dataframe(pd.DataFrame(table),hide_index=True,use_container_width=True)
with tab2:
    asset=st.selectbox("Varlık",list(ASSETS))
    r=rows.get(asset,{});context=r.get("context",{})
    st.write("Kaynak kimliği",r.get("data",{}));st.write("Piyasa rejimi",context)
    st.caption("Grafik isteğe bağlı taze sağlayıcı sorgusudur. Vadeli referanslar gerçek icra kontratı değildir.")
    frame=st.selectbox("Grafik zaman dilimi",["1h","15m","5m","4h","1d"])
    if st.button("Referans grafiğini yükle"):
        try:
            obs=fetch(asset,frame,Budget(8,30));b=obs.bars.tail(180)
            fig=go.Figure(go.Candlestick(x=b.index,open=b.open,high=b.high,low=b.low,close=b.close))
            fig.update_layout(template="plotly_dark",height=420,xaxis_rangeslider_visible=False,margin=dict(l=0,r=0,t=25,b=0))
            st.plotly_chart(fig,use_container_width=True);st.json(obs.metadata())
        except Exception as e:st.warning("Grafik kaynağı yok: "+str(e))
with tab3:
    a=st.selectbox("İşlem varlığı",list(ASSETS),key="tradeasset")
    row=rows.get(a,{});plan=row.get("plan")
    if plan:
        st.warning("Araştırma planı — onaylı al/sat sinyali değil.")
        c=st.columns(3);c[0].metric("Giriş",fmt(plan["entry"]));c[1].metric("İlk SL",fmt(plan["stop"]));c[2].metric("TP",fmt(plan["target"]))
        st.json(plan)
    else:st.info("Geçerli araştırma planı yok.")
    st.write("Karar",row.get("decision",{}));st.write("İlk görülen ileri plan",row.get("observed_forward",{}))
    st.write("Dondurulmuş ileri araştırmalar",data.get("forward_monitor",{}))
    st.subheader("Manuel pozisyon büyüklüğü")
    st.caption("Girdi değerleri kullanıcının seçtiği risk bütçesine göre örnek hesap; kayma/gap kaybı daha büyük olabilir.")
    c=st.columns(2);equity=c[0].number_input("Sermaye",min_value=0.,value=0.);risk=c[1].number_input("Risk bütçesi (%)",min_value=0.,max_value=100.,value=0.)
    c=st.columns(2);entry=c[0].number_input("Giriş fiyatı",min_value=0.,value=float(plan["entry"]) if plan else 0.);stop=c[1].number_input("SL fiyatı",min_value=0.,value=float(plan["stop"]) if plan else 0.)
    c=st.columns(2);mult=c[0].number_input("Kontrat çarpanı",min_value=.00001,value=1.);cost=c[1].number_input("Tahmini toplam maliyet (bp)",min_value=0.,value=float(ASSETS[a].cost_bps))
    try:st.metric("Teorik miktar",fmt(position_size(equity,risk,entry,stop,mult,cost),6))
    except ValueError:st.caption("Geçerli değerler girildiğinde miktar hesaplanır.")
    st.subheader("Portföy toplam stop riski")
    st.caption("Mevcut pozisyonlarını gir. Risk hesabı netleştirme yapmaz; gap kayıpları tahmini aşabilir.")
    pos=st.data_editor(pd.DataFrame(columns=["asset","direction","entry","stop","units","multiplier","cost_bps"]),
                       num_rows="dynamic",key="portfolio_positions",
                       column_config={"asset":st.column_config.SelectboxColumn("Varlık",options=list(ASSETS)),
                                      "direction":st.column_config.SelectboxColumn("Yön",options=["LONG","SHORT"]),
                                      **{k:st.column_config.NumberColumn(k,min_value=0.) for k in ("entry","stop","units","multiplier","cost_bps")}})
    if len(pos):
        from apex.portfolio import exposure
        try:st.json(exposure(pos.to_dict("records"),equity,risk,data.get("cross_market",{}).get("pairs",[])))
        except (ValueError,TypeError,KeyError):st.warning("Eksik veya geçersiz pozisyon/risk girdisi.")
with tab4:
    intel=data.get("intelligence",{});st.header("Makroekonomi ve olaylar")
    st.dataframe(pd.DataFrame(list(intel.get("macro",{}).values())),hide_index=True,use_container_width=True)
    st.write("ABD enflasyon, istihdam ve petrol stokları",intel.get("official",{}))
    st.write("Beklenti",intel.get("consensus",{}));st.write("Ekonomik takvim",intel.get("calendar",{}))
    for n in intel.get("news",[]):st.markdown(f"**{n['title']}** — {n['published_at']} · [Resmî kaynak]({n['source']})")
with tab5:
    intel=data.get("intelligence",{});st.write("Sermaye akışı",intel.get("flow",{}));st.write("COT pozisyonları",intel.get("positioning",{}));st.write("Zincir üstü",intel.get("chain",{}));st.write("Ortak risk bağlamı",data.get("cross_market",{}))
    st.write("Kripto ETF günlük yuvarlanmış akış",intel.get("etf_flows",{}))
    st.write("Kripto vadeli piyasa bağlamı",intel.get("derivatives",{}))
    st.caption("Funding ve açık pozisyon gerçek fon girişi veya agresif alım/satım anlamına gelmez.")
with tab6:
    st.header("Bağımsız strateji laboratuvarı")
    if rx:st.caption("Araştırma kaydı henüz okunamıyor.")
    for key,c in cells.items():
        with st.expander(f"{key} — {c.get('status','—')} · {c.get('measured',0)} test"):
            st.write("Kaynak",c.get("data",{}));st.write("Son aday",c.get("champion",{}));st.write("İleri araştırma",c.get("paper",{}))
    st.write("İlk ekonomik açıklama dönemleri / tarihsel teşhis",research.get("macro_history",{}));st.write("Teknik ve temel faktör birleşimleri / ileri ölçüm",research.get("factor_research",{}));arc,_=snapshot("archive_latest.json");st.write("Derin arşiv araştırması",arc)
    st.caption("Ölçülmüş aday, kazanan değildir. Eksik veri sıfır getiri sayılmaz. Geçmiş tekrar kullanılmış olabilir.")
with tab7:
    st.header("Sistem sağlığı")
    st.json(data.get("health",{}));st.json(data.get("intelligence",{}).get("errors",{}))
    st.write("[GitHub Actions](https://github.com/evsayar33-oss/apex_trade_intelligence/actions)")
    st.write("[Araştırma kaynakları ve açık kapsam](https://github.com/evsayar33-oss/apex_trade_intelligence/blob/main/docs/SCOPE.md)")
