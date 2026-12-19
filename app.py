"""Responsive, read-only APEX terminal. No trade submission or broker credentials."""
import json
from urllib.request import urlopen, Request
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from apex.config import ASSETS, GATE
from apex.risk import position_size
from apex.data import Budget, fetch
from apex.terminal_visuals import CSS, density_html, day_summary, event_html, local_date, asset_matrix_html
from apex.dashboard import (ASSET_NAMES, FRAMES_ORDER, age_minutes, asset_card, card_html,
                            coverage_matrix, fraction, fmt, label, measured_pairs, number,
                            safe_url, stamp, status_for)

st.set_page_config(page_title="APEX | Trade Intelligence",page_icon="◈",layout="wide")
st.markdown("""<style>
.block-container{padding-top:2rem;padding-bottom:3rem;max-width:1180px}
[data-testid="stAppViewContainer"]{background:radial-gradient(ellipse at 70% 0%,#15243a 0%,#0c1421 42%)}
h1,h2,h3{letter-spacing:-.035em}
h1{font-size:2.1rem!important}
.apex-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:2px 0 8px}
.apex-grid.assets{grid-template-columns:repeat(4,minmax(0,1fr))}
.apex-card{background:#142135;border:1px solid #29394e;border-radius:13px;padding:14px;min-width:0;overflow-wrap:anywhere;box-shadow:0 3px 12px #070d1625}
.apex-kicker,.apex-detail{color:#a7b9cd;font-size:.81rem;line-height:1.35}
.apex-value{font-size:clamp(1.13rem,2.1vw,1.65rem);font-weight:680;line-height:1.25;margin:7px 0;font-variant-numeric:tabular-nums;letter-spacing:-.025em}
.apex-asset-head{display:flex;justify-content:space-between;align-items:flex-start;gap:4px;flex-wrap:wrap}
.apex-asset-head strong{font-size:1.08rem;letter-spacing:.025em}
.apex-pill{font-size:.72rem;border:1px solid currentColor;border-radius:999px;padding:2px 7px;line-height:1.2}
.apex-change{font-size:.92rem;font-weight:600;margin:2px 0 7px}
.apex-change small{font-weight:400;color:#a7b9cd;font-size:.72rem}
.positive{color:#5ce1b3}.negative{color:#ff8493}.amber{color:#f6cb73}.warn{color:#ff9e79}.muted{color:#a7b9cd}.neutral{color:#f1f5f9}
[data-testid="stMetric"]{background:#142135;padding:12px;border:1px solid #29394e;border-radius:12px}
[data-testid="stMetricValue"]{font-variant-numeric:tabular-nums}
div[data-testid="stPlotlyChart"]{border:1px solid #29394e;border-radius:13px;overflow:hidden}
.stButton button,.stFormSubmitButton button{min-height:44px}
@media(max-width:850px){.apex-grid,.apex-grid.assets{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:600px){.block-container{padding:1.5rem .85rem 2rem}h1{font-size:1.65rem!important}
h2{font-size:1.3rem!important}.apex-card{padding:10px}.apex-grid{gap:7px}
.apex-kicker,.apex-detail{font-size:.75rem}.apex-value{font-size:1.19rem}.apex-pill{font-size:.65rem}
[data-testid="stMetricValue"]{font-size:1.3rem}}
@media(max-width:340px){.apex-grid,.apex-grid.assets{grid-template-columns:1fr}}
</style>""",unsafe_allow_html=True)

st.markdown("<style>"+CSS+"</style>",unsafe_allow_html=True)

BASE="https://raw.githubusercontent.com/evsayar33-oss/apex_trade_intelligence/state"
REPO="https://github.com/evsayar33-oss/apex_trade_intelligence"
PAGES=["Piyasa","Varlık grafiği","Plan ve risk","Makro / haber","Akış ve korelasyon","Araştırma","Sistem"]
@st.cache_data(ttl=45,show_spinner=False)
def snapshot(name):
    try:
        with urlopen(Request(BASE+"/"+name,headers={"User-Agent":"APEX terminal"}),timeout=10) as r:
            raw=r.read(2*1024*1024+1)
        if len(raw)>2*1024*1024: raise ValueError("snapshot capacity")
        result=json.loads(raw)
        if not isinstance(result,dict): raise ValueError("snapshot schema")
        return result,None
    except Exception as e: return {},type(e).__name__

@st.cache_data(ttl=300,show_spinner=False)
def github_read(kind):
    paths={"runs":"actions/runs?per_page=30","failures":"actions/runs?status=failure&per_page=30","issues":"issues?state=open&per_page=30"}
    try:
        url="https://api.github.com/repos/evsayar33-oss/apex_trade_intelligence/"+paths[kind]
        with urlopen(Request(url,headers={"User-Agent":"APEX terminal","Accept":"application/vnd.github+json"}),timeout=6) as r:
            raw=r.read(1024*1024+1)
        if len(raw)>1024*1024: raise ValueError("response capacity")
        return json.loads(raw),None
    except Exception as e: return None,type(e).__name__

@st.cache_data(ttl=45,show_spinner=False)
def chart_data(asset,frame):
    obs=fetch(asset,frame,Budget(8,30))
    return obs.bars.tail(180),obs.metadata()

def cards(items,assets=False):
    st.markdown('<div class="apex-grid'+(' assets' if assets else '')+'">'+"".join(items)+"</div>",unsafe_allow_html=True)

def details(title,obj):
    if obj:
        with st.expander(title): st.json(obj)

def source_link(url,label_text="Kaynak"):
    u=safe_url(url)
    if u:
        u=u.replace("(","%28").replace(")","%29").replace(" ","%20").replace("<","%3C").replace(">","%3E").replace("\n","%0A").replace("\r","%0D")
        st.markdown(f"[{label_text}]({u})")

def chart(fig,height=300,key=None):
    fig.update_layout(template="plotly_dark",paper_bgcolor="#111e2f",plot_bgcolor="#111e2f",
                      font=dict(color="#c4d2e3",size=12),height=height,autosize=True,
                      margin=dict(l=12,r=12,t=18,b=12),showlegend=False)
    fig.update_xaxes(gridcolor="#29394e",automargin=True)
    fig.update_yaxes(gridcolor="#29394e",automargin=True)
    st.plotly_chart(fig,use_container_width=True,theme=None,key=key,config={"displayModeBar":False,"responsive":True})

def bars(entries,axis="",digits=2,key=None):
    vals=[(k,number(v)) for k,v in entries if number(v) is not None]
    if not vals: st.caption("Ölçüm yok."); return
    fig=go.Figure(go.Bar(y=[k for k,_ in vals],x=[v for _,v in vals],orientation="h",
        marker_color=["#4dd4ab" if v>=0 else "#f08092" for _,v in vals],
        text=[f"{v:+.{digits}f}" for _,v in vals],textposition="auto",
        hovertemplate="%{y}: %{x}<extra></extra>"))
    fig.update_xaxes(title_text=axis,zerolinecolor="#91a2b9")
    fig.update_yaxes(autorange="reversed")
    chart(fig,max(190,48*len(vals)+55),key=key)

def forward_panel(monitor):
    if not monitor: st.info("İleri test kaydı yok."); return
    for key,record in sorted(monitor.items()):
        ev=record.get("independent_evidence",{}); parts=key.split("|")
        with st.container(border=True):
            st.subheader(" · ".join([parts[0],parts[-1]]) if len(parts)==4 else key)
            st.caption(key+" · "+label(record.get("category"))+" · "+("Onay kaydı var" if record.get("approval") is True else "Bağımsız onay yok"))
            for title,val,required in [
                ("Dondurma sonrası süre (gün)",ev.get("days_since_lock"),ev.get("required_days",GATE["forward_min_days"])),
                ("Bağımsız doğrulanan işlem",ev.get("independently_corroborated"),ev.get("required_trades",GATE["forward_min_trades"]))]:
                n=number(val);target=number(required)
                if n is not None and target and target>0: st.progress(max(0.,min(1.,n/target)),text=f"{title}: {n:.1f} / {target:g}")
                else: st.caption(title+": ölçüm yok")
            st.caption("İlk gözlemden kapanan: "+fmt(ev.get("settled_first_seen"),0)+" · "+label(ev.get("status")))
            details("İlk gözlem, bağımsız kanıt ve geçmiş tekrar (ayrı)",record)
    st.caption("Dondurma sonrası süre tek başına gerçek ileri test süresi değildir. Geçmiş tekrar ve ölçülmeyen işlemler kabul sayılmaz.")

data,error=snapshot("latest.json")
research,rx=snapshot("research.json")
age=age_minutes(data.get("observed_at"))
fresh=not error and age is not None and age<=45
rows={x["asset"]:x for x in data.get("assets",[]) if x.get("asset") in ASSETS}
cells=research.get("cells") if not rx else data.get("research",{}).get("cells")
cells=cells or {}
pairs=measured_pairs(cells)
matrix=coverage_matrix(cells)
measured=sum(v==2 for row in matrix for v in row)
monitor=data.get("forward_monitor",{})
intel=data.get("intelligence",{})
health=data.get("health",{})
approvals=sum(r.get("approval") is True for r in monitor.values())
st.markdown('<header class="apex-brand"><div class="apex-brandmark">A</div><div><div class="apex-brand-name">APEX Trade Intelligence</div><div class="apex-brand-detail">7 piyasa · Manuel karar desteği · Otomatik emir yok</div></div></header>',unsafe_allow_html=True)
nav=st.selectbox("Sayfa",PAGES,key="nav")
if st.button("↻ Verileri yenile",use_container_width=True):
    snapshot.clear();chart_data.clear();st.session_state.pop("loaded_chart",None);st.rerun()
if fresh: st.caption(f"● Gözlem: {stamp(data.get('observed_at'))} · {age:.0f} dk önce")
else: st.warning(f"Güncel işlem planı olarak kullanma. Son gözlem: {stamp(data.get('observed_at'))}"+(f" · {age:.0f} dk önce" if age is not None else " · Zaman/veri doğrulanamadı."))
if error: st.caption("Piyasa kaydı okunamadı: "+error)
if rx: st.caption("Araştırma kaydı okunamadı; varsa piyasa kaydındaki son kopya gösteriliyor.")

if nav=="Piyasa":
    cards([card_html("Referans kapsamı",f"{health.get('available','—')}/7","İşlem verisi onayı değil"),
           card_html("Ölçülen gruplar",f"{measured}/49" if cells else "—","Tekil varlık × vade"),
           card_html("İleri test",len(monitor) if data else "—","Dondurulmuş kayıt"),
           card_html("Bağımsız onay",approvals if data else "—","Araştırma kaydı", "amber" if not approvals else "neutral")])
    if cells: st.progress(measured/49,text=f"Ölçülen varlık / vade grupları: {measured} / 49 · kabul değil")
    st.subheader("Piyasa özeti")
    cards([asset_card(a,rows.get(a,{}),fresh) for a in ASSETS],assets=True)
    st.caption("Fiyatlar kaynak enstrümanına aittir; vadeli/ETF referansları gerçek icra kontratı değildir. 5 mum getirisi, işlem önerisi değildir.")
    st.subheader("Son 5 mum değişimi")
    bars([(a,f*100 if (f:=number(rows.get(a,{}).get("context",{}).get("return_5_bars"))) is not None else None) for a in ASSETS],"% · her varlığın gözlem vadesi")
    with st.expander("Neden beklemede?"):
        for a in ASSETS:
            d=rows.get(a,{}).get("decision",{})
            st.markdown(f"**{a}** — {status_for(rows.get(a,{}),fresh)[0]}")
            st.caption(" · ".join(label(x) for x in d.get("blockers",[])) or "Engel kaydı yok / veri yok")

elif nav=="Varlık grafiği":
    asset=st.selectbox("Varlık",list(ASSETS),format_func=lambda a:f"{a} · {ASSET_NAMES[a]}")
    row=rows.get(asset,{});ctx=row.get("context",{});meta=row.get("data",{})
    cards([asset_card(asset,row,fresh),card_html("ATR",fmt(ctx.get("atr")),"Kaynak fiyat birimi"),
           card_html("Volatilite oranı",fmt(ctx.get("volatility_ratio")),"Göreli oynaklık")])
    st.caption("Son kapanış: "+stamp(meta.get("last_closed"))+" · "+str(meta.get("kind","—")))
    frame=st.selectbox("Grafik vadesi",list(FRAMES_ORDER),index=list(FRAMES_ORDER).index("1h"))
    if st.button("Referans grafiğini yükle",type="primary",use_container_width=True):
        st.session_state["loaded_chart"]=(asset,frame)
    if st.session_state.get("loaded_chart")== (asset,frame):
        try:
            b,m=chart_data(asset,frame)
            fig=go.Figure(go.Candlestick(x=b.index,open=b.open,high=b.high,low=b.low,close=b.close,
                             increasing_line_color="#4dd4ab",decreasing_line_color="#f08092"))
            fig.update_layout(xaxis_rangeslider_visible=False,dragmode="pan")
            chart(fig,380)
            st.caption(f"{m.get('instrument','—')} · {m.get('provider','—')} · son kapanış {stamp(m.get('last_closed'))}")
            st.caption("Referans grafiği; emir verisi değildir.")
            details("Grafik kaynağı ve zaman damgası",m)
        except Exception as e: st.warning("Grafik kaynağı yok: "+str(e))
    else: st.caption("Sağlayıcı sorgusu yalnızca grafiği istediğinizde yapılır.")
    details("Kaynak kimliği ve rejim",{"data":meta,"context":ctx,"factors":row.get("factors",{})})

elif nav=="Plan ve risk":
    a=st.selectbox("İşlem varlığı",list(ASSETS),key="tradeasset")
    row=rows.get(a,{}); plan=row.get("plan") or {}; d=row.get("decision",{})
    status,tone=status_for(row,fresh)
    cards([card_html("Karar",status,"Manuel karar desteği",tone),
           card_html("Araştırma yönü",label(plan.get("direction")),"Onaylı emir değil")])
    if plan:
        st.warning("Araştırma planı — onaylı al/sat sinyali değil.")
        cards([card_html("Giriş",fmt(plan.get("entry"))),card_html("İlk SL",fmt(plan.get("stop")),"","negative"),card_html("TP",fmt(plan.get("target")),"","positive")])
        levels=[(k,number(plan.get(p)),c) for k,p,c in [("SL","stop","#f08092"),("Giriş","entry","#8fb7ff"),("TP","target","#4dd4ab")] if number(plan.get(p)) is not None]
        if len(levels)==3:
            fig=go.Figure(go.Scatter(x=[x[1] for x in levels],y=[x[0] for x in levels],mode="markers+text",
                text=[fmt(x[1]) for x in levels],textposition="top center",marker=dict(size=14,color=[x[2] for x in levels]),cliponaxis=False))
            chart(fig,190)
        details("Araştırma planı ayrıntıları",plan)
    else: st.info("Geçerli araştırma planı yok.")
    for b in d.get("blockers",[]): st.caption("• "+label(b))
    details("Karar ve ilk görülen ileri plan",{"decision":d,"observed_forward":row.get("observed_forward",{})})
    st.subheader("Manuel risk hesabı")
    from apex.risk_ui import render
    equity,risk=render(a,plan,ASSETS[a].cost_bps,cards)
    st.subheader("Portföy stop riski")
    st.caption("Manuel pozisyon ekle. Risk hesabı netleştirme yapmaz; fon hesabındaki açık risk alanına kendiniz aktarın.")
    positions=st.session_state.setdefault("positions",[])
    with st.form("add_position"):
        pa=st.selectbox("Pozisyon varlığı",list(ASSETS));side=st.selectbox("Yön",["LONG","SHORT"],format_func=label)
        c=st.columns(2);pe=c[0].number_input("Pozisyon giriş",min_value=0.);ps=c[1].number_input("Pozisyon SL",min_value=0.)
        c=st.columns(2);units=c[0].number_input("Miktar",min_value=0.,format="%.8f");pm=c[1].number_input("Çarpan",min_value=.00001,value=1.)
        pc=st.number_input("Toplam maliyet (bp) — gerçek tahminini gir",min_value=0.,value=None)
        if st.form_submit_button("Pozisyon ekle",use_container_width=True):
            if pc is not None and min(pe,ps,units,pm)>0 and ((side=="LONG" and pe>ps) or (side=="SHORT" and pe<ps)):
                positions.append(dict(asset=pa,direction=side,entry=pe,stop=ps,units=units,multiplier=pm,cost_bps=pc))
            else: st.warning("Giriş, SL, yön veya miktar geçersiz.")
    for i,p in enumerate(positions):
        with st.container(border=True):
            st.write(f"**{p['asset']} · {label(p['direction'])}**")
            st.caption(f"Giriş {fmt(p['entry'])} · SL {fmt(p['stop'])} · Miktar {fmt(p['units'],6)}")
            if st.button("Pozisyonu kaldır",key=f"remove_{i}"): positions.pop(i);st.rerun()
    if positions:
        from apex.portfolio import exposure
        try:
            result=exposure(positions,equity,risk,data.get("cross_market",{}).get("pairs",[]))
            cards([card_html("Stop + maliyet",fmt(result["loss_at_stops_plus_cost"]),"Sermaye birimi"),
                   card_html("Toplam risk",fmt(result["stop_risk_pct"])+"%"),card_html("Kalan bütçe",fmt(result["remaining_budget"]),"", "negative" if result["remaining_budget"]<0 else "neutral")])
            st.caption(label(result["status"]))
            bars(list(result["risk_by_asset"].items()),"Stop riski · sermaye birimi")
            details("Portföy hesap ve yoğunlaşma ayrıntıları",result)
        except (ValueError,TypeError,KeyError): st.warning("Eksik veya geçersiz pozisyon/risk girdisi.")
    st.subheader("İleri araştırmalar")
    forward_panel(monitor)

elif nav=="Makro / haber":
    consensus=intel.get("consensus",{});cal=intel.get("calendar",{})
    st.subheader("Ekonomik takvim")
    st.caption("Takvim: "+label(cal.get("status"))+" · Beklentiler: "+label(consensus.get("status"))+" · Saatler aşağıda seçilen saat diliminde")
    from apex.calendar_projection import calendar_tables
    zone=st.selectbox("Saat dilimi",["Europe/Nicosia","Europe/Istanbul","UTC","America/New_York"])
    events=cal.get("events",[])
    news=intel.get("news",[])
    days,tables,excluded=calendar_tables(events,news,zone)
    st.caption(f"{days[0]} – {days[-1]} · bugün + gelecek 15 gün · {zone}")
    st.caption("Takvim planlanan olayları; haberler yalnız yayımlanmış başlıkları gösterir. USD bağlantısı potansiyel etki kanalıdır, yön veya kesin etki tahmini değildir.")
    if cal.get("status")!="VERIFIED": st.warning("Takvim kaynak kapsamı eksik veya doğrulanmadı. Kayıt yok = veri setinde kayıt yok; olay olmadığı anlamına gelmez.")
    if not fresh: st.warning("Piyasa snapshot'ı eski veya eksik; takvim ve haber güncelliği garanti edilmez.")
    st.subheader("16 günlük olay yoğunluğu")
    scope=st.selectbox("Yoğunluk haritası — varlık",list(tables),key="density_asset")
    chosen=st.selectbox("Gün filtresi",["Tüm 16 gün",*days],key="calendar_day",
                        format_func=lambda d:local_date(d,True) if d in days else d)
    complete=cal.get("status")=="VERIFIED" and fresh
    st.markdown(density_html(day_summary(days,tables[scope],complete),chosen),unsafe_allow_html=True)
    st.markdown('<div class="asset-chips"><span class="asset-chip high">Yüksek</span><span class="asset-chip mid">Orta</span><span class="asset-chip indirect">Dolaylı</span><span class="asset-chip unknown">Belirsiz</span></div>',unsafe_allow_html=True)
    st.caption("Renk = planlı olayın kurala dayalı izleme önceliği; sayı = bilinen olay/haber. Boş gün güvenli işlem anlamına gelmez. Haber sayısı renge dahil değil.")
    with st.expander("Tüm varlıklar — 16 günlük etki matrisi",expanded=True):
        st.markdown(asset_matrix_html(days,tables,complete),unsafe_allow_html=True)
        st.caption("Y: yüksek · O: orta · D: dolaylı · ?: belirsiz veya kapsam eksik · —: kayıt yok. Küçük sayı planlı olay adedidir.")
    with st.expander("Etki sınıflandırması nasıl çalışır?"):
        st.write("Yüksek/orta: belirli makro açıklama ailesi için önceden belirlenmiş izleme kategorisi. Dolaylı: ikincil aktarım kanalı. Belirsiz: etki gücü için kural yok. Ölçülmüş fiyat etkisi veya yön tahmini değildir; önem piyasa rejimine göre değişebilir.")
        source_link("https://www.federalreserve.gov/newsevents/speech/jefferson20231009a.htm","Fed · finansal koşullar ve aktarım")
        source_link("https://www.eia.gov/finance/markets/crudeoil/balance.php","EIA · petrol arzı ve stoklar")
    st.subheader("USD — Dolar takvimi ve haberleri")
    mode=st.radio("Görüntüle",["Tümü","Takvim","Haber"],horizontal=True,key="event_kind")
    def display_calendar(key):
        raw=tables[key]
        filtered=[r for r in raw if (chosen=="Tüm 16 gün" or r["Gün"]==chosen) and (mode=="Tümü" or r["Tür"]==mode)]
        rendered=event_html(filtered)
        if rendered: st.markdown(rendered,unsafe_allow_html=True)
        else: st.info("Seçilen görünümde kayıt yok. Kaynak kapsamı eksik olabilir; gelecekte yayımlanacak haber bilinemez.")
        with st.expander("Tablo / kaynak kanıtları"):
            df=pd.DataFrame(raw)
            cols=["Gün","Saat","Tür","Olay / haber","Uyarı","Etki önceliği","Öncelikli kanallar","Diğer bağlantılar","Etki gerekçesi","Etki kanalı","Kaynak"]
            st.dataframe(df.reindex(columns=cols),hide_index=True,use_container_width=True,height=400,
                         column_config={"Kaynak":st.column_config.LinkColumn("Kaynak",display_text="Aç")})
    display_calendar("USD")
    st.subheader("Varlığa özel takvim ve haberler")
    target=st.selectbox("Varlık takvimi",list(ASSETS)+["Tümü"],key="event_asset",format_func=lambda x:x+" · "+ASSET_NAMES[x] if x in ASSETS else "Tümü")
    # Asset matrix includes both dated scheduled announcements and already-published news.
    chosen_assets=list(ASSETS) if target=="Tümü" else [target]
    filtered_assets={a:[r for r in tables[a] if mode=="Tümü" or r["Tür"]==mode] for a in chosen_assets}
    # Keep all 16 dates, even when the detail list is filtered to one day.
    from apex.flow_ui import asset_calendar_matrix
    st.markdown(asset_calendar_matrix(days,filtered_assets,complete,include_news=True),unsafe_allow_html=True)
    st.caption("T: planlı takvim · H: yayımlanmış haber. Y / O / D / ?: yüksek / orta / dolaylı / belirsiz izleme önceliği. Haber gelecekte varsayılmaz.")
    for a in chosen_assets:
        with st.expander(a+" · "+ASSET_NAMES[a]+" — olay ayrıntıları"):
            display_calendar(a)
    if excluded: st.caption(f"İlişkisi açıkça sınıflandırılmayan {excluded} kayıt tabloya alınmadı; ham kanıtta görülebilir.")
    st.subheader("Doğrulanmış açıklama beklentileri")
    expectations=[{"Dönem":v.get("period"),"Açıklama UTC":v.get("release_at"),"Beklenti (%)":v.get("expected"),
                   "Önceki (%)":v.get("previous"),"İlk gözlem":v.get("observed_at"),
                   "Kaynak":v.get("source"),"Durum":v.get("status","Kilitli CPI beklentisi")} for v in consensus.get("upcoming",[])]
    if expectations:
        st.dataframe(pd.DataFrame(expectations),hide_index=True,use_container_width=True,
                     column_config={"Kaynak":st.column_config.LinkColumn("Kaynak",display_text="Aç")})
    else: st.info("Doğrulanmış yaklaşan beklenti yok. Eksik tahmin yerine boş bırakılır.")
    surprise=consensus.get("last_surprise")
    if surprise:
        cards([card_html("CPI beklenti",fmt(surprise.get("expected"))+"%"),card_html("Gerçekleşen",fmt(surprise.get("actual"))+"%"),
               card_html("Fark",fmt(surprise.get("difference"))+" puan")])
    st.caption("Beklenti desteği şu anda yalnızca kimliği eşleşen aylık CPI verileri için geçerlidir; fiyat yönü tahmini değildir.")
    st.subheader("İleriye dönük olay hafızası")
    study,sx=snapshot("event_study.json")
    if sx or not study:
        st.info("İlk gerçek zamanlanmış olay gözlemleri bekleniyor.")
    else:
        counts=study.get("counts",{})
        cards([card_html("Bekleyen planlı olay",str(study.get("pending_events",0))),
               card_html("Ölçülen pencere",str(counts.get("MEASURED",0))),
               card_html("Eksik / çakışan pencere",str(sum(v for k,v in counts.items() if k!="MEASURED")))])
        st.caption("Son gözlem: "+str(study.get("observed_at","—"))+" · 1. ve 4. saatlik kapanış · her kaynak ayrı")
        rows=[]
        for r in study.get("cohorts",[]):
            family,asset,instrument,provider,kind,frame,window=r["group"]
            if target not in ("Tümü",asset): continue
            rows.append({"Olay":family,"Varlık":asset,"Enstrüman":instrument,"Sağlayıcı":provider,
                         "Tür":kind,"Kapanış":window,"Olay günü":r["n"],
                         "Medyan %":r.get("median_pct"),"P10 %":r.get("p10_pct"),"P90 %":r.get("p90_pct"),
                         "Durum":"Betimsel" if r["status"]=="DESCRIPTIVE_ONLY" else "Yetersiz örnek"})
        if rows: st.dataframe(pd.DataFrame(rows),hide_index=True,use_container_width=True)
        if study.get("recent"):
            with st.expander("Son olay gözlemleri ve eksik pencere kanıtları"):
                st.dataframe(pd.DataFrame(study["recent"]),hide_index=True,use_container_width=True)
    st.caption("En az 30 ayrı olay günü olmadan dağılım yok. Ham fiyat değişimi nedensel haber etkisi veya strateji getirisi değildir. Referans fiyatlar işlem yapılabilir fiyat sayılmaz.")
    macro=intel.get("macro",{})
    st.caption("Ekonomik göstergelerin yorumları Akış ve korelasyon sayfasına taşındı.")
    official=intel.get("official",{})
    st.subheader("Resmî açıklamalar / model tahmini")
    names={"CPIAUCSL":"TÜFE endeksi","PCEPI":"PCE endeksi","PAYEMS":"Tarım dışı istihdam (bin)","GDPNOW":"GDPNow model tahmini","WCESTUS1":"Petrol stokları"}
    cards([card_html(names.get(k,k),fmt(v.get("value")),str(v.get("period","—"))+" · "+label(v.get("status"))) for k,v in official.items()])
    details("Makro, resmî açıklama, beklenti ve takvim kanıtı",{"macro":macro,"official":official,"consensus":consensus,"calendar":cal,"news":news})

elif nav=="Akış ve korelasyon":
    from datetime import datetime,timezone
    from apex.flow_context import macro_view,asset_view,flow_rows,correlation_rows,rank_label,ROUTES,asset_macro_comment
    now=datetime.now(timezone.utc)
    monitor_doc,merr=snapshot("regime_monitor.json")
    mv=macro_view(intel.get("macro",{}),now)
    st.subheader("Piyasa stresi ve dolar baskısı")
    usd=mv["dollar"] or {}
    def score(v):return fmt(v,0)+"/100" if v is not None else "—"
    def metric(k,v,stress=False):
        tone="warn" if v is not None and (v>=80 or not stress and v<=20) else "muted" if v is None else "neutral"
        return card_html(k,score(v),rank_label(v,stress),tone)
    cards([metric("ABD finansal stres bağlamı",mv["stress"],True),
           metric("USD fiyat baskısı",usd.get("pressure")),
           metric("USD oynaklık stresi",usd.get("stress"),True),
           card_html("Stres kaynak kapsamı",f"{mv['stress_n']}/3","En az 2 geçerli seri")])
    st.caption("0–100, kendi geçmişi içindeki yüzdelik konumdur; korku/açgözlülük anketi veya işlem olasılığı değildir. ABD stres bağlamı: mevcut VIX, HY faiz farkı ve NFCI seviye yüzdeliklerinin medyanı (en az iki seri). USD geniş dolar endeksi günlük; saatlik USD ölçümü yok.")
    if usd: st.caption("USD veri dönemi: "+str(usd.get("period","—"))+" · 5 gözlem değişimi: "+fmt(usd.get("delta")))
    if not fresh: st.warning("Piyasa özeti eski veya eksik. Yorumlar güncel işlem planı olarak kullanılmamalı.")
    st.subheader("Varlık bazında rejim ve fiyat baskısı")
    from apex.flow_ui import regime_matrix, interpretation_cards
    if merr: st.info("Yeni rejim üretim kaydı bekleniyor. Eski veriden skor üretilmez.")
    hourly={a:asset_view(monitor_doc.get("hourly",{}).get(a,{}),"1h",now) for a in ASSETS}
    daily={a:asset_view(monitor_doc.get("daily",{}).get(a,{}),"1d",now) for a in ASSETS}
    st.markdown(regime_matrix(hourly,daily),unsafe_allow_html=True)
    st.caption("Saatlik ve günlük ayrı gerçek kapanışlar; stres = 20 getiri standart sapmasının, baskı = son 5 getiri toplam bileşiğinin önceki 100–252 geçerli gözlem içindeki yüzdelik konumu. 80/20 eşikleri betimsel; optimizasyon veya yön önerisi değil.")
    st.caption("Son rejim kontrolü: "+stamp(monitor_doc.get("observed_at"))+" · Tetikleme: "+str(monitor_doc.get("trigger","—"))+" · Gerçek schedule saat kayıtları (son 48 kayıt): "+str(len(monitor_doc.get("history",[]))))
    failed=[a for a,r in monitor_doc.get("daily_attempts",{}).items() if r.get("status")!="OBSERVED"]
    if failed: st.warning("Son günlük kaynak denemesi eksik: "+", ".join(failed)+". Önceki kapanışın zamanı ayrı gösterilir.")
    a=st.selectbox("Analiz edilecek varlık",list(ASSETS),key="flow_asset")
    st.subheader(a+" · Otomatik piyasa yorumu")
    st.caption(ROUTES[a])
    st.write(asset_macro_comment(intel.get("macro",{}),a,now))
    for frame,view in [("1h",hourly[a]),("1d",daily[a])]:
        d=view["data"]
        with st.container(border=True):
            st.markdown("**"+("Saatlik" if frame=="1h" else "Günlük")+" rejim · "+label(view["regime"])+"**")
            cards([metric("Oynaklık stresi",view["stress"],True),metric("Fiyat baskısı",view["pressure"])])
            if not view["valid"]: st.warning("Kapanış eski, kaynak yok veya zaman damgası doğrulanamadı. Yeni rejim çıkarımı yok.")
            elif view["stress"] is not None and view["pressure"] is not None:
                st.write(rank_label(view["stress"],True)+". "+rank_label(view["pressure"])+". Bu iki ölçüm farklıdır; yüksek stres yükseliş sırasında da görülebilir.")
            else: st.info("Yeterli geçmiş veya kesintisiz saatlik mum yok; skor tamamlanmadı.")
            st.caption("Kapanış: "+stamp(d.get("last_closed"))+" · "+str(d.get("instrument","—"))+" · "+str(d.get("provider","—")))
    rows_flow=flow_rows(intel,a,now)
    if rows_flow:
        st.subheader("Varlığa özel akış ve pozisyonlanma")
        st.markdown(interpretation_cards(rows_flow),unsafe_allow_html=True)
    else: st.info("Bu varlık için doğrudan fon akışı veya pozisyonlanma kaynağı mevcut değil; dolar bağlamı yerine geçmez.")
    st.subheader("Ekonomik göstergeler — yorum")
    st.markdown(interpretation_cards(mv["rows"]),unsafe_allow_html=True)
    st.subheader("Varlık korelasyonu")
    correlations=data.get("cross_market",{}).get("pairs",[])
    selected=st.selectbox("Korelasyon filtresi",["Tümü",*ASSETS],key="corr_asset")
    rel=correlation_rows(correlations,selected)
    if rel:
        st.markdown("**En güçlü gözlenen ilişkiler**")
        st.markdown(interpretation_cards([{"name":r["pair"],"value":fmt(r["correlation"]),"available":True,
            "movement":r["relation"],"period":str(r["observations"])+" eşleşen 1h getiri · "+stamp(r["last"]),"comment":r["meaning"]} for r in rel[:7]]),unsafe_allow_html=True)
    else: st.info("Yeterli eşzamanlı ölçüm yok.")
    cmap={(p["a"],p["b"]):p for p in correlations if p.get("a") in ASSETS and p.get("b") in ASSETS}
    assets=list(ASSETS);zs=[];texts=[]
    for aa in assets:
        rr=[];t=[]
        for bb in assets:
            p=cmap.get((aa,bb),cmap.get((bb,aa),{}));v=number(p.get("correlation"))
            rr.append(v);t.append(f"{v:.2f}" if v is not None else "—")
        zs.append(rr);texts.append(t)
    if cmap:
        with st.expander("Tüm eşzamanlı korelasyon matrisi",expanded=True):
            fig=go.Figure(go.Heatmap(z=zs,x=assets,y=assets,text=texts,texttemplate="%{text}",zmin=-1,zmax=1,
                colorscale=[[0,"#5788c5"],[.5,"#29394e"],[1,"#d4a348"]],showscale=True,colorbar=dict(title="r",tickvals=[-1,0,1]),hoverongaps=False))
            fig.update_yaxes(autorange="reversed");chart(fig,330)
    st.caption("Mavi: ters yön · gri: zayıf · sarı: aynı yön. En az 30, en çok 120 eşzamanlı 1h referans getirisi. ±0,75 güçlü izleme eşiği; sabit ilişki, nedensellik veya risk azalması garantisi değil.")
    if rel:
        with st.expander("Tüm ilişki gözlemleri ve zamanları"):
            st.dataframe(pd.DataFrame(rel),hide_index=True,use_container_width=True)
    details("Ham kaynak ve rejim kanıtı",{"intelligence":intel,"regime":monitor_doc,"cross_market":data.get("cross_market",{})})

elif nav=="Araştırma":
    st.subheader("Tarihsel araştırma kapsamı")
    cards([card_html("Ölçülmüş grup",f"{measured}/49" if cells else "—","Tekil varlık × vade"),
           card_html("Ölçülen deneme",fmt(sum(number(c.get("measured")) or 0 for c in cells.values()),0) if cells else "—","Kabul sayısı değil"),
           card_html("Kaynak hücresi",len(cells) if cells else "—","Birden çok kaynak olabilir")])
    if cells: st.progress(measured/49,text=f"Araştırma ölçüm kapsamı: {measured}/49 · kabul değil")
    st.caption("Araştırma kaydı: "+stamp(research.get("observed_at"))+" · Ölçüm, tarihsel yeterlilik veya bağımsız onay değildir.")
    fig=go.Figure(go.Heatmap(z=matrix,x=list(FRAMES_ORDER),y=list(ASSETS),zmin=0,zmax=2,
        colorscale=[[0,"#25364a"],[.249,"#25364a"],[.25,"#b58a44"],[.749,"#b58a44"],[.75,"#329d84"],[1,"#329d84"]],
        text=[["✓" if v==2 else "…" if v==1 else "—" for v in row] for row in matrix],texttemplate="%{text}",showscale=False,hoverinfo="skip"))
    fig.update_yaxes(autorange="reversed");chart(fig,310)
    st.caption("✓ Ölçüldü · … Kayıt var · — Kayıt yok. Yeşil kabul anlamına gelmez.")
    a=st.selectbox("Araştırma varlığı",list(ASSETS),key="research_asset")
    frame=st.selectbox("Araştırma vadesi",list(FRAMES_ORDER),key="research_frame")
    matches=pairs.get((a,frame),[])
    if not matches: st.info("Bu varlık / vade için kayıt yok.")
    for key,c in matches:
        with st.container(border=True):
            st.write(f"**{key}**");meta=c.get("data",{});champ=c.get("champion",{});oos=champ.get("normal_cost_oos",{})
            cards([card_html("Ölçüm",fmt(c.get("measured"),0),label(c.get("status"))),
                   card_html("Mum",fmt(meta.get("bars"),0),str(meta.get("kind","—"))),
                   card_html("Tarihsel 1× net",fraction(oos.get("net_return")),"Tekrar kullanılan teşhis"),
                   card_html("Tarihsel düşüş",fraction(oos.get("max_drawdown")),"Bağımsız ileri test değil")])
            st.caption(f"{meta.get('instrument','—')} · {meta.get('provider','—')} · {stamp(meta.get('from'))} – {stamp(meta.get('last_closed'))}")
            details("Aday, kaynak ve ileri araştırma",{"data":meta,"champion":champ,"paper":c.get("paper",{})})
            timings=champ.get("timing_diagnostics",{}).get("by_entry_time",[])
            if timings:
                st.caption("Geçmiş zamanlama teşhisi · öneri değildir")
                bars([(str(t.get("entry_bucket"))+f" (n={t.get('trades','—')})",t.get("mean_r")) for t in timings],"Ortalama R",key="timing_"+key)
    st.subheader("Dondurulmuş ileri testler")
    forward_panel(monitor)
    arc,ax=snapshot("archive_latest.json")
    details("Derin arşiv araştırması",arc)
    if ax: st.caption("Arşiv kaydı okunamadı: "+ax)
    details("İlk ekonomik açıklama dönemleri",research.get("macro_history",{}))
    details("Teknik ve temel faktör birleşimleri",research.get("factor_research",{}))

elif nav=="Sistem":
    st.subheader("Üretim sağlığı")
    ops,ox=snapshot("operations.json")
    modes=ops.get("modes",{})
    cards([card_html("Piyasa verisi",f"{health.get('available','—')}/7","Referans kapsamı"),
           card_html("Makro / haber",label(intel.get("status"))),
           card_html("Piyasa gözlemi", "Taze" if fresh else "Eski / eksik",stamp(data.get("observed_at")),"positive" if fresh else "warn")])
    for mode,name in [("market","Piyasa"),("research","Araştırma"),("archive","Arşiv")]:
        v=modes.get(mode,{})
        with st.container(border=True):
            st.write(f"**{name} · {label(v.get('status'))}**")
            st.caption(f"{stamp(v.get('observed_at'))} · Tetikleme: {v.get('trigger','—')} · Cron: {v.get('schedule','—')}")
            if str(v.get("run_id","")).isdigit(): st.link_button("Actions kaydı",REPO+"/actions/runs/"+str(v["run_id"]))
            details("Üretim ayrıntısı",v)
    if ox: st.caption("Operasyon kaydı okunamadı: "+ox)
    st.caption("Son operasyon kaydı, 7 günlük schedule sürekliliği veya kabul kanıtı değildir.")
    from apex.terminal_tables import evidence_errors
    arc,ax=snapshot("archive_latest.json")
    problems=evidence_errors(data,research,arc,ops,{"Piyasa state":error,"Araştırma state":rx,"Operasyon state":ox,"Arşiv state":ax})
    st.subheader("Kaynak ve üretim sorunları")
    if problems: st.dataframe(pd.DataFrame(problems),hide_index=True,use_container_width=True)
    else: st.caption("Okunan kayıtlarda hata raporu yok; bu tam sistem sağlığı kanıtı değildir.")
    st.subheader("GitHub Actions — son 30 çalışma")
    runs,gherr=github_read("runs")
    ghrows=[]
    if isinstance(runs,dict):
        for run in runs.get("workflow_runs",[]):
            ghrows.append({"Zaman":stamp(run.get("created_at")),"İş":run.get("name"),"Dal":run.get("head_branch"),"Tetikleme":run.get("event"),"Durum":run.get("conclusion") or run.get("status"),"Kanıt":safe_url(run.get("html_url"))})
        failures=[v for v in ghrows if v["Durum"] in ("failure","timed_out","cancelled","action_required","startup_failure","stale")]
        cards([card_html("Görülen çalışma",len(ghrows)),card_html("Başarısız / kesilen",len(failures),"Son 30 kayıt","warn" if failures else "neutral")])
        if ghrows: st.dataframe(pd.DataFrame(ghrows),hide_index=True,use_container_width=True,column_config={"Kanıt":st.column_config.LinkColumn("Actions",display_text="Aç")})
    else: st.warning("Actions okunamadı: "+str(gherr or "yanıt geçersiz"))
    with st.expander("Daha eski başarısız çalışmalar (son 30 failure)"):
        past,perr=github_read("failures")
        if isinstance(past,dict):
            past_rows=[{"Zaman":stamp(v.get("created_at")),"İş":v.get("name"),"Dal":v.get("head_branch"),"Tetikleme":v.get("event"),"Kanıt":safe_url(v.get("html_url"))} for v in past.get("workflow_runs",[])]
            if past_rows: st.dataframe(pd.DataFrame(past_rows),hide_index=True,use_container_width=True,column_config={"Kanıt":st.column_config.LinkColumn("Log / çalışma",display_text="Aç")})
            else: st.caption("Bu sorguda başarısız çalışma kaydı yok.")
        else: st.warning("Başarısız çalışma geçmişi okunamadı: "+str(perr or "yanıt geçersiz"))
    st.subheader("Açık GitHub sorunları — ilk 30 kayıt")
    issues,iherr=github_read("issues")
    if isinstance(issues,list):
        issue_rows=[{"No":v.get("number"),"Başlık":v.get("title"),"Güncelleme":stamp(v.get("updated_at")),
                     "Etiket":", ".join(x.get("name","") for x in v.get("labels",[])),"Kanıt":safe_url(v.get("html_url"))} for v in issues if "pull_request" not in v]
        if issue_rows: st.dataframe(pd.DataFrame(issue_rows),hide_index=True,use_container_width=True,column_config={"Kanıt":st.column_config.LinkColumn("Issue",display_text="Aç")})
        else: st.caption("İlk sayfada açık Issue kaydı yok.")
    else: st.warning("Issues okunamadı: "+str(iherr or "yanıt geçersiz"))
    st.caption("GitHub API önbelleği 5 dk. Son kayıtlar ve raporlanan kaynak hataları; tüm geçmiş logların veya henüz raporlanmamış hataların taraması değildir.")
    details("Sistem sağlığı ve kaynak hataları",{"health":health,"errors":intel.get("errors",{})})
    st.link_button("GitHub Actions",REPO+"/actions")
    st.link_button("Araştırma kapsamı",REPO+"/blob/main/docs/SCOPE.md")
    st.link_button("Arşivleme kabul koşulları",REPO+"/issues/4")
