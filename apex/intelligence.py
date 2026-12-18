"""Public macro/news/market context. Release time, observation time, and source stay separate."""
from datetime import datetime,timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode
from xml.etree import ElementTree as ET
import csv,io,os,json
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
def fred_context(budget,now):
    url="https://fred.stlouisfed.org/graph/fredgraph.csv?"+urlencode({"id":",".join(SERIES)})
    raw=budget.read(url).decode("utf-8-sig");data=pd.read_csv(io.StringIO(raw))
    dates=pd.to_datetime(data.iloc[:,0],errors="coerce")
    out={}
    for s,label in SERIES.items():
        if s not in data:continue
        x=pd.to_numeric(data[s],errors="coerce")
        valid=x.notna()&dates.notna()&(dates.dt.date<now.date())
        z=x[valid];d=dates[valid]
        if len(z):
            out[s]={"label":label,"value":float(z.iloc[-1]),"period":str(d.iloc[-1].date()),
                    "change_5_observations":float(z.iloc[-1]-z.iloc[-6]) if len(z)>5 else None,
                    "observed_at":now.isoformat(),"source":url,"basis":"CURRENT_VINTAGE_NOT_HISTORICAL_RELEASE"}
    if not out:raise Unavailable("no usable FRED observations")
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

def derivatives_context(budget,now):
    out={}
    for asset in ("BTC","ETH"):
        fields={};errors={}
        for key,endpoint in {"funding":"premiumIndex","open_interest":"openInterest"}.items():
            try:
                url=f"https://fapi.binance.com/fapi/v1/{endpoint}?symbol={asset}USDT"
                r=budget.json(url)
                if r.get("symbol")!=asset+"USDT":raise Unavailable("instrument mismatch")
                fields[key]={"value":float(r["lastFundingRate" if key=="funding" else "openInterest"]),
                             "timestamp":pd.to_datetime(r["time"],unit="ms",utc=True).isoformat(),"source":url}
            except (Unavailable,ValueError,KeyError,TypeError) as e:errors[key]=str(e)
        out[asset]={"instrument":asset+"USDT perpetual","observed_at":now.isoformat(),"values":fields,"errors":errors}
    return out

def collect(budget,now):
    result={"observed_at":now.isoformat(),"status":"PARTIAL","macro":{},"news":[],"derivatives":{},"errors":{},
            "consensus":{"status":"UNVERIFIED","reason":"No release-time-matched archived consensus; no synthetic surprise"},
            "calendar":{"status":"UNVERIFIED","reason":"Exact forthcoming release clocks not yet reconciled; block event-sensitive plans"},
            "flow":{"status":"UNAVAILABLE","reason":"No confirmed full multi-venue order tape or ETF flow at this observation"}}
    try:result["macro"]=fred_context(budget,now)
    except (Unavailable,ValueError,KeyError,TypeError) as e:result["errors"]["macro"]=str(e)
    result["news"],err=rss_context(budget,now);result["errors"].update(err)
    result["derivatives"]=derivatives_context(budget,now)
    result["calendar"]=calendar(budget,now)
    result["positioning"]=positioning(budget,now)
    result["chain"]=chain(budget,now)
    result["flow"]={"status":"PARTIAL","assets":{}}
    for asset in ("BTC","ETH"):
        try:result["flow"]["assets"][asset]=observed_taker_flow(asset,"1h",budget,now)
        except (Unavailable,TypeError,ValueError,KeyError,IndexError) as e:result["flow"]["assets"][asset]={"status":"UNAVAILABLE","reason":str(e)}
    result["observed_at"]=now_utc().isoformat()
    return result
