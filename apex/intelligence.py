"""Public macro/news/market context. Release time, observation time, and source stay separate."""
from datetime import datetime,timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode
from xml.etree import ElementTree as ET
import csv,io,os,json,zipfile,math
import pandas as pd
from .data import Unavailable,now_utc,observed_taker_flow
from .events import calendar,positioning,chain
from .strategies import digest

SERIES={"DGS2":"2y US yield","DFII10":"10y real yield","DTWEXBGS":"broad dollar",
        "VIXCLS":"VIX","BAMLH0A0HYM2":"HY credit spread","NFCI":"financial conditions",
        "DCOILBRENTEU":"Brent spot daily reference","M2SL":"US money supply",
        "T10YIE":"10y breakeven inflation"}
RSS={"FED":"https://www.federalreserve.gov/feeds/press_all.xml",
     "EIA":"https://www.eia.gov/rss/todayinenergy.xml",
     "BLS":"https://www.bls.gov/feed/bls_latest.rss"}
ASSET_TAGS={"BTC":["bitcoin","crypto","stablecoin"],"ETH":["ethereum","ether","crypto"],
            "NQ":["technology","semiconductor","artificial intelligence","nasdaq"],
            "SPX":["employment","inflation","federal reserve","earnings","tariff"],
            "BRENT":["oil","petroleum","crude","opec","refinery"],
            "XAU":["gold","real yield","central bank"],"XAG":["silver","solar","industrial"]}
def _fred_csv(raw):
    """Recognize encodings/containers explicitly, bound decompression and validate the schema."""
    import gzip,zipfile
    max_bytes=8*1024*1024
    if raw.startswith(b"\x1f\x8b"):
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as z:raw=z.read(max_bytes+1)
    elif raw.startswith(b"PK\x03\x04"):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            csvs=[x for x in z.infolist() if x.filename.lower().endswith(".csv")]
            if len(csvs)!=1 or csvs[0].file_size>max_bytes:raise Unavailable("FRED archive schema")
            with z.open(csvs[0]) as zf:raw=zf.read(max_bytes+1)
    if len(raw)>max_bytes:raise Unavailable("FRED payload limit")
    data=pd.read_csv(io.BytesIO(raw),encoding="utf-8-sig")
    if len(data.columns)<2 or str(data.columns[0]).lower() not in ("date","observation_date"):
        raise Unavailable("FRED CSV schema")
    return data

def fred_context(budget,now):
    base="https://fred.stlouisfed.org/graph/fredgraph.csv?"
    start=str((now-pd.Timedelta(days=730)).date())
    out={};errors={}
    def attempt(series):
        url=base+urlencode({"id":",".join(series),"cosd":start,"coed":str(now.date())})
        data=_fred_csv(budget.read(url))
        dates=pd.to_datetime(data.iloc[:,0],errors="coerce")
        for s in series:
            if s not in data:continue
            x=pd.to_numeric(data[s],errors="coerce")
            valid=x.notna()&dates.notna()&(dates.dt.date<now.date())
            df=pd.DataFrame({"value":x[valid],"period":dates[valid]}).drop_duplicates("period").sort_values("period")
            if len(df):
                z=df.value;d=df.period
                from .regime_monitor import macro_ranks
                out[s]={"ranks":macro_ranks(z),"label":SERIES[s],"value":float(z.iloc[-1]),"period":str(d.iloc[-1].date()),
                        "change_5_observations":float(z.iloc[-1]-z.iloc[-6]) if len(z)>5 else None,
                        "first_seen_at":now_utc().isoformat(),"source":url,"basis":"CURRENT_VINTAGE_NOT_HISTORICAL_RELEASE"}
                if s=="DTWEXBGS":
                    from .outlook import estimate
                    out[s]["outlook"]=estimate(pd.Series(z.to_numpy(),index=pd.DatetimeIndex(d)),1)
    try:attempt(list(SERIES))
    except (Unavailable,ValueError,KeyError,TypeError,OSError,EOFError,zipfile.BadZipFile) as e:errors["batch"]=str(e)
    # Independent requests isolate malformed batch responses; provider cooldown is honored.
    for s in SERIES:
        if s in out:continue
        try:attempt([s])
        except (Unavailable,ValueError,KeyError,TypeError,OSError,EOFError,zipfile.BadZipFile) as e:errors[s]=str(e)
    return out,errors

def treasury_context(budget,now):
    root="https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"+str(now.year)+"/all"
    url=root+"?"+urlencode({"type":"daily_treasury_yield_curve","field_tdr_date_value":now.year,"_format":"csv"})
    raw=budget.read(url);data=pd.read_csv(io.BytesIO(raw),encoding="utf-8-sig")
    if "Date" not in data or "2 Yr" not in data or "10 Yr" not in data:raise Unavailable("Treasury curve schema")
    dates=pd.to_datetime(data["Date"],errors="coerce");valid=dates.notna()&(dates.dt.date<now.date())
    rows=pd.DataFrame({"date":dates[valid],"2y":pd.to_numeric(data["2 Yr"],errors="coerce")[valid],"10y":pd.to_numeric(data["10 Yr"],errors="coerce")[valid]}).dropna().sort_values("date")
    if rows.empty:raise Unavailable("Treasury empty curve")
    from .regime_monitor import macro_ranks
    last=rows.iloc[-1];out={}
    for col,name,label in (("2y","UST_2Y","Treasury 2-year nominal yield"),("10y","UST_10Y","Treasury 10-year nominal yield")):
        out[name]={"ranks":macro_ranks(rows[col]),"label":label,"value":float(last[col]),"period":str(last["date"].date()),"change_5_observations":float(last[col]-rows[col].iloc[-6]) if len(rows)>5 else None,
                   "first_seen_at":now_utc().isoformat(),"source":url,"basis":"OFFICIAL_TREASURY_CURRENT_VINTAGE"}
    return out

def rss_context(budget,now):
    items=[];errors={}
    for name,url in RSS.items():
        try:
            root=ET.fromstring(budget.read(url))
            for node in root.findall(".//item")[:12]:
                title=(node.findtext("title") or "").strip()
                link=(node.findtext("link") or "").strip()
                stamp=node.findtext("pubDate")
                if not title or not link.startswith("https://") or not stamp:continue
                published=pd.Timestamp(parsedate_to_datetime(stamp))
                if published.tzinfo is None or published>now:continue
                tags=[a for a,words in ASSET_TAGS.items() if any(w in title.lower() for w in words)]
                items.append({"id":digest([name,link]),"title":title[:220],"source":link,"publisher":name,
                              "published_at":published.isoformat(),"first_seen_at":now_utc().isoformat(),
                              "assets":tags or ["ALL"],"direction":"UNRESOLVED","expectation":"UNAVAILABLE",
                              "basis":"OFFICIAL_HEADLINE_CONTEXT_ONLY"})
        except (Unavailable,ValueError,TypeError,ET.ParseError) as e:errors[name]=str(e)
    return items,errors

def _derivative_point(r, field, stamp, now, source, venue, instrument, unit):
    value=float(r[field]);time=pd.to_datetime(int(r[stamp]),unit="ms",utc=True)
    age=(now-time).total_seconds()
    if not math.isfinite(value) or not -60<=age<=900 or unit=="base_asset" and value<0:raise Unavailable("invalid or stale derivative point")
    return {"value":value,"timestamp":time.isoformat(),"source":source,"venue":venue,"instrument":instrument,"unit":unit}

def derivatives_context(budget,now):
    out={}
    for asset in ("BTC","ETH"):
        fields={};errors={};binance=asset+"USDT";okx=asset+"-USDT-SWAP"
        for key,endpoint in {"funding":"premiumIndex","open_interest":"openInterest"}.items():
            try:
                url=f"https://fapi.binance.com/fapi/v1/{endpoint}?symbol={binance}"
                r=budget.json(url)
                if r.get("symbol")!=binance:raise Unavailable("instrument mismatch")
                fields[key]=_derivative_point(r,"lastFundingRate" if key=="funding" else "openInterest","time",now,url,"binance",binance,"per_funding_interval" if key=="funding" else "base_asset")
            except (Unavailable,ValueError,KeyError,TypeError) as e:errors["binance_"+key]=str(e)
        if len(fields)!=2:
            for key,endpoint in {"funding":"funding-rate","open_interest":"open-interest"}.items():
                if key in fields:continue
                try:
                    url=f"https://www.okx.com/api/v5/public/{endpoint}?instId={okx}"
                    if key=="open_interest":url+="&instType=SWAP"
                    obj=budget.json(url)
                    if obj.get("code")!="0" or len(obj["data"])!=1:raise Unavailable("OKX response schema")
                    r=obj["data"][0]
                    if r.get("instId")!=okx:raise Unavailable("instrument mismatch")
                    point=_derivative_point(r,"fundingRate" if key=="funding" else "oiCcy","ts",now,url,"okx",okx,"per_funding_interval" if key=="funding" else "base_asset")
                    if key=="funding":
                        point["funding_at"]=pd.to_datetime(int(r["fundingTime"]),unit="ms",utc=True).isoformat()
                        point["basis"]="PUBLISHED_CURRENT_FUNDING_QUOTE_NOT_SETTLED_RATE"
                    fields[key]=point
                except (Unavailable,ValueError,KeyError,TypeError,IndexError) as e:errors["okx_"+key]=str(e)
        out[asset]={"instrument":asset+" USDT perpetual; see per-field venue and instrument","observed_at":now.isoformat(),"values":fields,"errors":errors}
    return out

def collect(budget,now):
    result={"observed_at":now.isoformat(),"status":"PARTIAL","macro":{},"news":[],"derivatives":{},"errors":{},
            "consensus":{"status":"UNVERIFIED","reason":"No release-time-matched archived consensus; no synthetic surprise"},
            "calendar":{"status":"UNVERIFIED","reason":"Exact forthcoming release clocks not yet reconciled; block event-sensitive plans"},
            "flow":{"status":"UNAVAILABLE","reason":"No confirmed full multi-venue order tape or ETF flow at this observation"}}
    result["macro"],macro_errors=fred_context(budget,now)
    if macro_errors:result["errors"]["macro"]=macro_errors
    try:result["macro"].update(treasury_context(budget,now))
    except (Unavailable,ValueError,KeyError,TypeError,OSError) as e:result["errors"]["treasury"]=str(e)
    result["news"],err=rss_context(budget,now);result["errors"].update(err)
    result["derivatives"]=derivatives_context(budget,now)
    from .liquidity import collect_order_books
    result["order_books"]=collect_order_books(budget,now)
    result["calendar"]=calendar(budget,now)
    result["positioning"]=positioning(budget,now)
    result["chain"]=chain(budget,now)
    result["flow"]={"status":"PARTIAL","assets":{}}
    for asset in ("BTC","ETH"):
        try:result["flow"]["assets"][asset]=observed_taker_flow(asset,"1h",budget,now)
        except (Unavailable,TypeError,ValueError,KeyError,IndexError) as e:result["flow"]["assets"][asset]={"status":"UNAVAILABLE","reason":str(e)}
    from .etf_flow import collect as etf_collect
    result["etf_flows"]=etf_collect(budget,now)
    from .official import official
    result["official"]=official(budget,now)
    result["observed_at"]=now_utc().isoformat()
    return result
