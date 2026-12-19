"""Conservative Turkish interpretation for existing observations, no trading model."""
from datetime import datetime,timezone
from statistics import median
from .dashboard import number,timestamp,fmt
from .config import ASSETS

MACRO = {
    "VIXCLS":("S&P 500 beklenen oynaklık","Yüksek seviye daha geniş beklenen fiyat dalgalanmasını gösterir; yön vermez.",7),
    "BAMLH0A0HYM2":("Riskli şirket tahvili faiz farkı","Genişleyen fark kredi riskine karşı daha yüksek prim talebi gösterebilir.",7),
    "NFCI":("Finansal koşullar (haftalık)","Pozitif değer ortalamadan sıkı, negatif değer gevşek finansal koşulları gösterir.",15),
    "DTWEXBGS":("Geniş USD endeksi","Artış, geniş döviz sepetine karşı doların güçlenmesini gösterir.",7),
    "DGS2":("ABD 2 yıllık nominal faiz","Artış faiz ve iskonto oranı kanalı üzerinden riskli varlıkları etkileyebilir.",7),
    "UST_2Y":("ABD 2 yıllık nominal faiz (Treasury)","Artış faiz ve iskonto oranı kanalında yukarı hareketi gösterir.",7),
    "DFII10":("ABD 10 yıllık reel faiz","Artış, faiz getirmeyen metallerin fırsat maliyetini artırabilir.",7),
    "UST_10Y":("ABD 10 yıllık nominal faiz","Nominal faiz hareketi; reel faiz veya dolar endeksi yerine geçmez.",7),
    "T10YIE":("10 yıllık başabaş enflasyon","Tahvil fiyatlarından türetilen enflasyon telafisi; doğrudan gerçekleşen enflasyon değildir.",7),
    "M2SL":("ABD para arzı (aylık)","Para stoku değişimi; anlık fon akımı veya piyasa alımı değildir.",75),
    "DCOILBRENTEU":("Brent spot günlük referans","Spot petrol fiyatının değişimi; vadeli işlem kotasyonu değildir.",10)
}
ROUTES={"BTC":"USD ve finansal koşullar / risk iştahı; ETF ve kripto türevleri ayrı izlenir.",
        "ETH":"USD ve finansal koşullar / risk iştahı; ETH'ye özgü ETF ve türev verileri ayrı izlenir.",
        "NQ":"Nominal faiz ve iskonto oranı; hisse volatilitesi bağlamı.",
        "SPX":"Hisse oynaklığı, kredi koşulları ve faiz beklentileri.",
        "BRENT":"Petrol arzı ve talebi; dolar dolaylı bağlamdır, petrol yönü değildir.",
        "XAU":"Reel faiz ve USD fırsat maliyeti; metal pozisyonlanması.",
        "XAG":"Reel faiz, dolar ve sanayi talebi; metal pozisyonlanması."}

def age_days(value,now):
    if not value:return None
    d=timestamp(value)
    if d is None:
        try:d=datetime.fromisoformat(str(value)).replace(tzinfo=timezone.utc)
        except (ValueError,TypeError):return None
    return (now-d).total_seconds()/86400

def valid_time(value,now,max_days):
    n=age_days(value,now)
    return n is not None and 0<=n<=max_days

def rank(row,key):
    r=(row.get("ranks") or {}).get(key)
    if not isinstance(r,dict):return None
    v=number(r.get("rank"));n=number(r.get("n"))
    return v if v is not None and 0<=v<=100 and n is not None and n>=100 else None

def rank_label(v,stress=False):
    if v is None:return "Ölçüm yok"
    if stress:return "Yüksek stres" if v>=80 else "Düşük oynaklık / stres" if v<=20 else "Orta stres"
    return "Güçlü yukarı baskı" if v>=80 else "Güçlü aşağı baskı" if v<=20 else "Orta fiyat baskısı"

def macro_view(macro,now=None):
    now=now or datetime.now(timezone.utc);rows=[];stress=[];dollar=None
    for code,(name,meaning,maxage) in MACRO.items():
        p=macro.get(code,{})
        v=number(p.get("value"));delta=number(p.get("change_5_observations"))
        available=v is not None and valid_time(p.get("period"),now,maxage)
        movement="Artıyor" if delta is not None and delta>0 else "Azalıyor" if delta is not None and delta<0 else "Sabit" if delta==0 else "Değişim ölçülmedi"
        if not available:movement="Veri eski / eksik"
        level=rank(p,"level_rank") if available else None
        if code in ("VIXCLS","BAMLH0A0HYM2","NFCI") and level is not None:stress.append(level)
        if code=="DTWEXBGS" and available:
            dollar={"pressure":rank(p,"change_rank"),"stress":rank(p,"volatility_rank"),"period":p.get("period"),"delta":delta}
        comment=meaning
        if available and code=="NFCI":comment=("Ortalamadan sıkı." if v>0 else "Ortalamadan gevşek." if v<0 else "Ortalama koşullar.")+" "+meaning
        rows.append({"name":name,"value":fmt(v),"period":p.get("period","—"),"movement":movement,
                     "rank":level,"comment":comment,"available":available,"source":p.get("source")})
    stress_value=round(median(stress),1) if len(stress)>=2 else None
    return {"stress":stress_value,"stress_n":len(stress),"dollar":dollar,"rows":rows}

def asset_view(record,frame,now=None):
    now=now or datetime.now(timezone.utc);d=record.get("data") or {}
    maxage=2/24 if frame=="1h" else 2
    valid=record.get("status")=="OBSERVED" and d.get("frame")==frame and valid_time(d.get("last_closed"),now,maxage) and valid_time(d.get("observed_at"),now,maxage)
    out={"valid":valid,"data":d,"regime":record.get("regime","unknown") if valid else "unknown"}
    for k in ("stress","pressure"):
        r=record.get(k)
        n=number(r.get("n")) if isinstance(r,dict) else None
        v=number(r.get("rank")) if isinstance(r,dict) else None
        out[k]=v if valid and n is not None and n>=100 and v is not None and 0<=v<=100 else None
    return out

def flow_rows(intel,a,now=None):
    now=now or datetime.now(timezone.utc);out=[]
    def add(name,p,key,clock,days,interpret,format_value=fmt):
        v=number(p.get(key));date=p.get(clock)
        ok=v is not None and valid_time(date,now,days)
        out.append({"name":name,"value":format_value(v),"period":date or "—","available":ok,
                    "comment":interpret(v) if ok else "Güncel doğrulanabilir değer yok; yön çıkarımı yapılmaz.",
                    "source":p.get("source")})
    if a in ("BTC","ETH"):
        add("ETF net akışı (milyon USD)",intel.get("etf_flows",{}).get(a,{}),"net_usd_millions","period",7,
            lambda v:("Net giriş" if v>0 else "Net çıkış" if v<0 else "Net akış sıfır")+"; yayıncının tamamlanmış gün toplamı, tek başına fiyat yönü değil.")
        derivatives=intel.get("derivatives",{}).get(a,{}).get("values",{})
        add("Funding",derivatives.get("funding",{}),"value","timestamp",1/24,
            lambda v:("Pozitif: uzun taraf kısa tarafa ödeme yapar." if v>0 else "Negatif: kısa taraf uzun tarafa ödeme yapar." if v<0 else "Nötr funding.")+" Kalabalık pozisyon ihtimali; fiyat yönü kanıtı değil.",lambda v:fmt(v*100,4)+"%" if v is not None else "—")
        add("Açık pozisyon (baz varlık)",derivatives.get("open_interest",{}),"value","timestamp",1/24,
            lambda v:"Açık kontrat miktarı. Tek değer artış, düşüş veya alım yönü göstermez; zaman serisi gerekir.")
        add("Taker dengesizliği",intel.get("flow",{}).get("assets",{}).get(a,{}),"quote_imbalance","last_closed",2/24,
            lambda v:("Agresif alış hacmi fazla." if v>0 else "Agresif satış hacmi fazla." if v<0 else "Agresif hacimler dengeli.")+" Yalnız ölçülen borsa mumu, toplam piyasa değil.",lambda v:fmt(v*100)+"%" if v is not None else "—")
        add("MVRV",intel.get("chain",{}).get(a,{}),"mvrv","period",7,
            lambda v:("Piyasa değeri gerçekleşen toplam değerin üstünde." if v>1 else "Piyasa değeri gerçekleşen toplam değerin altında." if v<1 else "İki değer eşit.")+" Değerleme bağlamı; al/sat sinyali değil.")
    if a in ("XAU","XAG"):
        add("COT spekülatif net / açık pozisyon",intel.get("positioning",{}).get(a,{}),"spec_net_oi_fraction","position_date",21,
            lambda v:("Net uzun" if v>0 else "Net kısa" if v<0 else "Net dengeli")+" spekülatif pozisyon; haftalık veri, anlık akış değil.",lambda v:fmt(v*100)+"%" if v is not None else "—")
    return out

def correlation_rows(pairs,asset="Tümü"):
    result=[]
    for p in pairs:
        a,b=p.get("a"),p.get("b");v=number(p.get("correlation"));n=number(p.get("observations"))
        if a not in ASSETS or b not in ASSETS or a==b or v is None or abs(v)>1 or n is None or n<30 or asset not in ("Tümü",a,b):continue
        relation="Güçlü aynı yön" if v>=.75 else "Güçlü ters yön" if v<=-.75 else "Orta aynı yön" if v>=.4 else "Orta ters yön" if v<=-.4 else "Zayıf ilişki"
        meaning="Aynı yönlü pozisyonlar risk yoğunlaştırabilir." if v>=.75 else "Ters yönlü pozisyonlar risk yoğunlaştırabilir." if v<=-.75 else "Ölçülen dönemde daha sınırlı ilişki; çeşitlendirme garantisi değil."
        result.append({"pair":a+" / "+b,"correlation":v,"spearman":number(p.get("spearman")),
            "downside_correlation":number(p.get("downside_correlation")),"rolling":p.get("rolling") or {},
            "lag_diagnostics":p.get("lag_diagnostics") or [],"observations":int(n),"relation":relation,
            "meaning":meaning+" Eşzamanlı korelasyon nedensellik göstermez.",
            "last":p.get("last_aligned")})
    return sorted(result,key=lambda r:abs(r["correlation"]),reverse=True)

def asset_macro_comment(macro,a,now=None):
    """Report observed channels, not a directional forecast or weighted trading signal."""
    now=now or datetime.now(timezone.utc)
    channels={"BTC":["DTWEXBGS","DGS2","VIXCLS"],"ETH":["DTWEXBGS","DGS2","VIXCLS"],
              "NQ":["DTWEXBGS","DGS2","VIXCLS"],"SPX":["DGS2","VIXCLS","BAMLH0A0HYM2"],
              "BRENT":["DTWEXBGS","DCOILBRENTEU"],"XAU":["DTWEXBGS","DFII10"],
              "XAG":["DTWEXBGS","DFII10"]}.get(a,[])
    facts=[];missing=[]
    for code in channels:
        p=macro.get(code,{})
        if code=="DGS2" and not valid_time(p.get("period"),now,7):
            code="UST_2Y";p=macro.get(code,{})
        delta=number(p.get("change_5_observations"))
        if number(p.get("value")) is None or delta is None or not valid_time(p.get("period"),now,MACRO[code][2]):
            missing.append(MACRO[code][0]);continue
        facts.append(MACRO[code][0]+(" yükseldi" if delta>0 else " geriledi" if delta<0 else " değişmedi")+" ("+fmt(delta)+", "+str(p.get("period"))+").")
    return " ".join(facts)+(" Eksik kanal: "+", ".join(missing)+"." if missing else "")+" Farklı aktarım kanalları birlikte değerlendirilir; net fiyat yönü bu gözlemlerden kesin çıkarılamaz."
