"""Streamlit-only manual calculator; calculations remain in fund_risk."""
import streamlit as st
import plotly.graph_objects as go
from .fund_risk import Trade, Fund, calculate
from .dashboard import fmt, card_html, number

def scenario_chart(title, entries, key):
    values=[(label, number(v)) for label,v in entries if number(v) is not None]
    if not values:return
    st.markdown("**"+title+"**")
    fig=go.Figure(go.Bar(x=[v for _,v in values],y=[k for k,_ in values],orientation="h",
        marker_color=["#f28a98" if v<0 else "#75d5bb" for _,v in values],
        text=[fmt(v) for _,v in values],textposition="auto",
        hovertemplate="%{y}: %{x:,.2f}<extra></extra>"))
    fig.update_layout(template="plotly_dark",paper_bgcolor="#111e2f",plot_bgcolor="#111e2f",
        margin=dict(l=12,r=12,t=8,b=10),height=170+max(0,len(values)-2)*34,showlegend=False)
    fig.update_xaxes(title="Hesap parası",zeroline=True,zerolinecolor="#a4b9ce")
    fig.update_yaxes(autorange="reversed",automargin=True)
    st.plotly_chart(fig,use_container_width=True,theme=None,key=key,config={"displayModeBar":False,"responsive":True})

def render(a,plan,default_cost,cards):
    mode=st.radio("Hesap türü",["Kişisel sermaye","Fon / challenge"],horizontal=True,key="calc_mode")
    fund=mode=="Fon / challenge"
    st.caption("Hesap para biriminde girin. Fon firmanızın güncel sözleşmesini esas alın; otomatik uygunluk veya geçiş onayı verilmez.")
    def n(label,default=None,minval=0.,maxval=None,step=None,precision=None):
        opts={"min_value":minval,"value":default}
        if maxval is not None: opts["max_value"]=maxval
        if step is not None: opts["step"]=step
        if precision is not None: opts["format"]=precision
        return st.number_input(label,**opts)
    with st.form("risk_calculation_"+a+str(fund)):
        st.markdown("**Sermaye ve işlem**")
        equity=n("Mevcut equity (açık K/Z dahil)",None)
        risk=n("İşlem risk bütçesi (%)",None,maxval=100.)
        direction=st.radio("İşlem yönü",["long","short"],format_func=lambda x:"LONG" if x=="long" else "SHORT",horizontal=True,index=1 if plan.get("direction")=="SHORT" else 0)
        c=st.columns(3)
        entry=c[0].number_input("Giriş",min_value=0.,value=number(plan.get("entry")),format="%.6f")
        stop=c[1].number_input("SL",min_value=0.,value=number(plan.get("stop")),format="%.6f")
        target=c[2].number_input("TP",min_value=0.,value=number(plan.get("target")),format="%.6f")
        with st.expander("Kontrat, maliyet ve pozisyon sınırları",expanded=True):
            mult=n("Çarpan (1 fiyat puanı / 1 lot başına hesap parası)",1.,minval=.00000001,precision="%.8f")
            cost=n("Toplam giriş + çıkış maliyeti (bp)",float(default_cost))
            st.caption("Maliyet varsayılanı araştırma tahminidir; gerçek komisyon ve spread ile değiştirin.")
            extra=n("Lot başına ek maliyet / kayma",0.)
            lot=n("Lot / kontrat adımı",1.,minval=.00000001,step=.001,precision="%.8f")
            minimum=n("Asgari lot / kontrat",1.,minval=.00000001,step=.001,precision="%.8f")
            maximum=n("Azami ek lot / kontrat (0 = sınır yok)",0.,step=.001,precision="%.8f")
            reserve=n("Açık pozisyonların equity'den SL'ye ek riski",0.)
            buffer=n("Ek güvenlik payı (hesap parası)",0.)
            winrate=n("Varsayımsal kazanma oranı (%)",50.,maxval=100.)
            loss_streak=st.number_input("Fon zarar tabanına sığdırılacak ardışık tam SL sayısı",min_value=1,value=1,step=1) if fund else 1
        f=None
        if fund:
            st.markdown("**Firmanın kuralları — manuel**")
            initial=n("Başlangıç fon büyüklüğü")
            balance=n("Mevcut bakiye (kapanmış sonuçlar)")
            daily_base=n("Firmanın gün başı referans bakiyesi / equity")
            st.caption("Gün başı değeri, firmanın kendi saat dilimine ve reset kuralına göre girilmeli.")
            daily_unit=st.selectbox("Günlük zarar limiti birimi",["Hesap parası","% başlangıç","% gün başı"])
            daily=n("Azami günlük zarar (boş = kural yok)")
            total_unit=st.selectbox("Toplam zarar limiti birimi",["Hesap parası","% başlangıç"])
            total=n("Azami toplam zarar")
            st.caption("Yüzde seçeneğinde 5 = %5. Günlük reset referansı ayrı girilir.")
            dd=st.selectbox("Toplam drawdown tipi",["static","eod","intraday"],format_func=lambda x:{"static":"Sabit","eod":"Gün sonu zirvesini takip eden","intraday":"Anlık equity zirvesini takip eden"}[x])
            peak=n("İlgili zirve bakiye / equity (takip eden kural için)",0.)
            cap=st.checkbox("Takip eden zarar tabanını başlangıç sermayesinde durdur")
            official_day=n("Firmanın gösterdiği günlük equity tabanı (isteğe bağlı)",None,minval=-1e12)
            official_total=n("Firmanın gösterdiği toplam equity tabanı (isteğe bağlı)",None,minval=-1e12)
            st.caption("Resmî taban girilirse hesaplanan tabanın yerine geçer.")
            target_unit=st.selectbox("Kâr hedefi birimi",["Hesap parası","% başlangıç"])
            tp=n("Kâr hedefi (başlangıca ek)")
            best=n("Şimdiye kadarki en iyi gün net kârı",0.)
            consistency=n("En iyi gün / toplam kâr sınırı (%) — boş = yok",None,maxval=100.)
            with st.expander("İşlem ve süre kuralları",expanded=True):
                min_days=st.number_input("Asgari işlem günü",min_value=0,value=0)
                done_days=st.number_input("Tamamlanan geçerli işlem günü",min_value=0,value=0)
                min_trades=st.number_input("Asgari kapanmış işlem",min_value=0,value=0)
                closed=st.number_input("Toplam kapanmış işlem",min_value=0,value=0)
                min_prof_days=st.number_input("Asgari kârlı işlem günü (0 = yok)",min_value=0,value=0)
                done_prof_days=st.number_input("Tamamlanan geçerli kârlı gün",min_value=0,value=0)
                prof_day_amount=n("Kârlı gün için asgari net kâr",0.)
                daily_max=st.number_input("Azami günlük işlem (boş = yok)",min_value=0,value=None,step=1)
                today=st.number_input("Bugün kullanılan işlem hakkı",min_value=0,value=0)
                total_max=st.number_input("Azami toplam işlem (boş = yok)",min_value=0,value=None,step=1)
                days_left=st.number_input("Kalan kullanılabilir işlem günü (bugün dahil, boş = sınırsız)",min_value=0,value=None,step=1)
                profit_cap=n("Sert günlük kâr sınırı (boş = yok)")
                today_pnl=n("Bugünkü net kâr / zarar",0.,minval=-1e12)
                breach=st.checkbox("Daha önce kural ihlali oldu")
                st.caption("Haber yasağı, gece/hafta sonu taşıma, kârlı gün tanımı, ölçekleme ve diğer özel hükümler ayrıca kontrol edilir.")
            if all(x is not None for x in (initial,balance,daily_base,total,tp)):
                daily_amount=daily if daily is None or daily_unit=="Hesap parası" else daily*(initial if daily_unit=="% başlangıç" else daily_base)/100
                total_amount=total if total_unit=="Hesap parası" else total*initial/100
                target_amount=tp if target_unit=="Hesap parası" else tp*initial/100
                f=Fund(initial,balance,daily_base,daily_amount,total_amount,dd,peak,cap,official_day,official_total,target_amount,best,consistency,
                       min_days,done_days,min_trades,closed,daily_max,today,days_left,total_max,profit_cap,today_pnl,breach,min_prof_days,done_prof_days,prof_day_amount)
        submit=st.form_submit_button("Hesapla",type="primary",use_container_width=True)
    key="risk_result_"+a+str(fund)
    if submit:
        st.session_state.pop(key,None)
        try:
            if None in (equity,risk,entry,stop,target) or (fund and f is None): raise ValueError("Gerekli boş alanları doldurun.")
            t=Trade(equity,risk,entry,stop,target,direction,mult,cost,extra,lot,minimum,maximum,reserve,buffer,winrate,loss_streak)
            st.session_state[key]=(calculate(t,f),equity,risk)
        except (ValueError,TypeError,ArithmeticError) as e: st.error(str(e))
    saved=st.session_state.get(key)
    if not saved: return 0.,0.
    r,equity,risk=saved
    st.caption("Son hesaplanan girdiler · değişiklikleri uygulamak için tekrar Hesapla.")
    if r["blocked"]: st.error(" · ".join(r["blocked"]))
    if not r["units"]: st.warning("Mevcut varsayımlar altında asgari lot için yer yok.")
    elif r["win"]<=0: st.warning("TP getirisi maliyetleri karşılamıyor.")
    cards([card_html("Üst miktar sınırı",fmt(r["units"],8),"Lot adımına aşağı yuvarlandı"),
           card_html("SL + maliyet",fmt(r["loss"]),"Tahmini zarar","negative"),
           card_html("TP − maliyet",fmt(r["win"]),"Tahmini net sonuç","positive" if r["win"]>0 else "negative"),
           card_html("Net R:R",fmt(r["net_rr"]),"Başabaş: "+fmt(r["break_even_pct"])+"%"),
           card_html("Risk için kalan",fmt(r["available"]),"Açık risk ve tampon düşülmüş"),
           card_html("İşlem başına beklenti",fmt(r["expected"]),"Varsayımsal kazanma oranı")])
    scenario_chart("SL ve TP senaryoları", [("SL net",-r["loss"]),("TP net",r["win"])],"risk_scenario_"+a+str(fund))
    available=number(r["available"])
    if available is not None and available>0:
        st.progress(min(1.,max(0.,r["loss"]/available)),text="Hesaplanan SL / kullanılabilir risk: "+fmt(r["loss"]/available*100)+"%")
    if fund:
        st.markdown("**Limitler ve hedef senaryosu**")
        cards([card_html("Günlük zarar tabanı",fmt(r["daily_floor"]),"Kalan: "+fmt(r["daily_room"])),
               card_html("Toplam zarar tabanı",fmt(r["total_floor"]),"Kalan: "+fmt(r["total_room"])),
               card_html("Hedef bakiye",fmt(r["target_balance"]),"Tutarlılık alt sınırı dahil"),
               card_html("Kalan net kâr",fmt(r["remaining_profit"])),
               card_html("Minimum kazanan işlem",fmt(r["min_wins"],0),"Hepsi TP varsayımı"),
               card_html("Alt işlem sınırı",fmt(r["lower_bound_trades"],0),"Hedef + asgari gün + işlem; yeni günler sıfırdan"),
               card_html("Beklenti senaryosu",fmt(r["mean_trades"],0),"Pozitif beklenti varsa"),
               card_html("Gün / toplam kayıp serisi",f"{fmt(r['daily_losses'],0)} / {fmt(r['total_losses'],0)}","Taban sabit, aynı miktar"),
               card_html("Bugün kalan işlem",fmt(r["remaining_today"],0),"Boş = limit belirtilmedi"),
               card_html("Dönem işlem kapasitesi",fmt(r["period_capacity"],0),"Girilen tavanlara göre"),
               card_html("Kalan asgari gün / işlem",f"{r['min_days_left']} / {r['min_trades_left']}"),
               card_html("En iyi gün payı",fmt(r["best_share_pct"])+"%","Mevcut kapanmış kâr"),
               card_html("Kalan kârlı gün",r["profitable_days_left"],"Sıfırdan kârlı gün başına ideal TP: "+fmt(r["wins_per_profitable_day"],0))])
        scenario_chart("Kalan zarar limitleri (hesaplanan)",[("Günlük",r["daily_room"]),("Toplam",r["total_room"])],"fund_room_"+a)
        if r["capacity_conflict"]: st.warning("Girilen süre / işlem kapasitesi, bu sabit miktar senaryosunun alt sınırını karşılamıyor.")
        st.caption("Yeni zirve, reset, yeni en iyi gün ve değişen işlem miktarı sonucu değiştirir. Azami toplam işlem sayısı ancak firmanın süre veya işlem sınırı girilirse belirlenebilir. Bu hesap geçiş garantisi değildir.")
    st.caption("Gap, spread, kayma, funding, döviz dönüşümü ve teminat gereksinimi gerçek kaybı değiştirebilir. Çarpan ve lot adımı broker enstrümanıyla eşleşmeli.")
    return equity,risk
