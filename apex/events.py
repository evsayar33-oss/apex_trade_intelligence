"""Conservative official-calendar identity and public positioning/on-chain snapshots."""
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
from urllib.parse import urlencode
import re,math
import pandas as pd
from .data import Unavailable,now_utc
from .vendor.fomc_schedule import FOMC_DATES

BLS_SCHEDULES={
    "CPI":("Consumer Price Index","https://www.bls.gov/schedule/news_release/cpi.htm"),
    "NFP":("Employment Situation","https://www.bls.gov/schedule/news_release/empsit.htm"),
    "PPI":("Producer Price Index","https://www.bls.gov/schedule/news_release/ppi.htm"),
    "JOLTS":("Job Openings and Labor Turnover Survey","https://www.bls.gov/schedule/news_release/jolts.htm")}
def parse_bls(text,title):
    if title not in text:raise Unavailable("BLS identity")
    rows=re.findall(r'<tr class="release-list-(?:even|odd)-row">\s*<td>([^<]+)</td>\s*<td>([^<]+)</td>\s*<td>([^<]+)</td>',text)
    out={}
    for period,day,clock in rows:
        try:
            d=pd.Timestamp(day.strip().replace(".","")+" "+clock.strip()).tz_localize("America/New_York").tz_convert("UTC")
        except (ValueError,TypeError):continue
        if period in out:raise Unavailable("duplicate period")
        out[period]=d
    if not out:raise Unavailable("schedule rows unavailable")
    return out

def calendar(budget,now):
    items=[];errors={}
    for key,(title,url) in BLS_SCHEDULES.items():
        try:
            for period,date in parse_bls(budget.read(url).decode("utf-8-sig"),title).items():
                if now-pd.Timedelta(days=1)<=date<=now+pd.Timedelta(days=45):
                    items.append({"event":key,"period":period,"release_at":date.isoformat(),"source":url,"basis":"OFFICIAL_BLS_SCHEDULE","assets":["ALL"]})
        except (Unavailable,ValueError,UnicodeError) as e:errors[key]=str(e)
    from .calendar_extra import parse_bea,parse_eia,parse_census_retail
    try:
        # Page year must be explicit, particularly across December/January.
        html=budget.read("https://www.bea.gov/news/schedule").decode("utf-8-sig")
        year_match=re.search(r"Year\s+(20\d{2})",re.sub(r"<[^>]+>"," ",html))
        if not year_match:raise ValueError("BEA year unidentified")
        items.extend(parse_bea(html,now,int(year_match[1])))
        if (now+pd.Timedelta(days=45)).year>now.year:
            html=budget.read("https://www.bea.gov/news/schedule/next-year").decode("utf-8-sig")
            year_match=re.search(r"Year\s+(20\d{2})",re.sub(r"<[^>]+>"," ",html))
            if not year_match or int(year_match[1])!=now.year+1:raise ValueError("BEA next-year identity")
            items.extend(parse_bea(html,now,now.year+1))
    except (Unavailable,ValueError,UnicodeError) as e:errors["BEA"]=str(e)
    try:items.extend(parse_eia(budget.read("https://www.eia.gov/petroleum/supply/weekly/schedule.php").decode("utf-8-sig"),now))
    except (Unavailable,ValueError,UnicodeError) as e:errors["EIA"]=str(e)
    try:items.extend(parse_census_retail(budget.read("https://www.census.gov/retail/release_schedule.html").decode("utf-8-sig"),now))
    except (Unavailable,ValueError,UnicodeError) as e:errors["Census Retail"]=str(e)
    # Pinned Tier1 reviewed policy dates; time convention is indicative, not a live schedule verification.
    for day in FOMC_DATES:
        date=pd.Timestamp(day+" 14:00",tz="America/New_York").tz_convert("UTC")
        if now-pd.Timedelta(days=1)<=date<=now+pd.Timedelta(days=45):
            items.append({"event":"FOMC","release_at":date.isoformat(),"source":"https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm","basis":"PINNED_DATE_EXPECTED_CLOCK_VERIFY_OFFICIAL","assets":["ALL"]})
    return {"status":"PARTIAL" if items else "UNAVAILABLE","events":sorted(items,key=lambda x:x["release_at"]),"errors":errors,
            "reason":"Official BLS/EIA/BEA where available; FOMC expected clock and unscheduled events not comprehensively verified"}

COT_CODES={"XAU":"088691","XAG":"084691"}
def positioning(budget,now):
    out={}
    for asset,code in COT_CODES.items():
        try:
            url="https://publicreporting.cftc.gov/resource/6dca-aqww.json?"+urlencode({
                "$where":f"cftc_contract_market_code='{code}'","$order":"report_date_as_yyyy_mm_dd DESC","$limit":"3"})
            rows=budget.json(url);r=rows[0]
            date=pd.Timestamp(r["report_date_as_yyyy_mm_dd"],tz="UTC")
            if r.get("cftc_contract_market_code")!=code or not 0<=(now-date).days<=21:raise Unavailable("COT identity or stale")
            oi=float(r["open_interest_all"])
            if oi<=0:raise Unavailable("invalid OI")
            val=(float(r["noncomm_positions_long_all"])-float(r["noncomm_positions_short_all"]))/oi
            if not math.isfinite(val):raise Unavailable("nonfinite COT")
            out[asset]={"position_date":r["report_date_as_yyyy_mm_dd"],"spec_net_oi_fraction":val,"first_seen_at":now_utc().isoformat(),
                        "source":url,"basis":"FIRST_OBSERVED_COT_NOT_RELEASE_CLOCK_OR_CAPITAL_FLOW"}
        except (Unavailable,TypeError,ValueError,KeyError,IndexError) as e:out[asset]={"status":"UNAVAILABLE","reason":str(e)}
    return out

def archived_mvrv(asset,budget,now):
    import io
    url=f"https://raw.githubusercontent.com/coinmetrics/data/master/csv/{asset.lower()}.csv"
    df=pd.read_csv(io.BytesIO(budget.read(url)))
    dates=pd.to_datetime(df["time"],utc=True,errors="coerce")
    if "CapMVRVCur" in df:
        ratio=pd.to_numeric(df["CapMVRVCur"],errors="coerce")
    elif {"CapMrktCurUSD","CapRealUSD"}.issubset(df.columns):
        ratio=pd.to_numeric(df["CapMrktCurUSD"],errors="coerce")/pd.to_numeric(df["CapRealUSD"],errors="coerce")
    else:raise Unavailable("matching MVRV metric unavailable")
    valid=dates.notna()&(dates<now.normalize())&(dates>=now-pd.Timedelta(days=7))&ratio.gt(0)&ratio.map(math.isfinite)
    points=pd.DataFrame({"date":dates[valid],"ratio":ratio[valid]}).sort_values("date")
    if points.empty or points.date.duplicated().any():raise Unavailable("MVRV archive stale or duplicate")
    r=points.iloc[-1]
    return {"mvrv":float(r.ratio),"period":r.date.isoformat(),"first_seen_at":now_utc().isoformat(),
            "basis":"COIN_METRICS_CURRENT_VINTAGE_NONCOMMERCIAL_RESEARCH","source":url,"attribution":"Coin Metrics CC BY-NC 4.0"}

def blockchain_mvrv(budget,now):
    from html import unescape
    url="https://www.blockchain.com/explorer/charts/mvrv"
    html=budget.read(url).decode("utf-8-sig")
    body=" ".join(unescape(re.sub(r"<[^>]*>"," ",html)).split())
    if "Bitcoin Market Value to Realised Value" not in body:raise Unavailable("MVRV page identity")
    found=re.findall(r"The MVRV ratio stood at ([0-9]+(?:\.[0-9]+)?) on ([A-Z][a-z]{2} \d{1,2}, \d{4})",body)
    if len(set(found))!=1:raise Unavailable("dated MVRV publisher summary missing")
    value,day=found[0];date=pd.Timestamp(day,tz="UTC")
    if not 0<=(now-date).days<=7 or float(value)<=0:raise Unavailable("MVRV summary stale")
    return {"mvrv":float(value),"period":date.isoformat(),"first_seen_at":now_utc().isoformat(),
            "basis":"BLOCKCHAIN_COM_ROUNDED_DATED_PUBLISHER_SUMMARY","source":url}

def chain(budget,now):
    out={}
    for asset in ("BTC","ETH"):
        try:
            url="https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?"+urlencode({"assets":asset.lower(),"metrics":"CapMrktCurUSD,CapRealUSD","frequency":"1d","start_time":str((now-pd.Timedelta(days=7)).date()),"page_size":20})
            records=budget.json(url)["data"];pairs=[]
            for r in records:
                if r.get("asset")!=asset.lower() or pd.Timestamp(r["time"])>=now:continue
                try:m=float(r["CapMrktCurUSD"]);v=float(r["CapRealUSD"])
                except (TypeError,KeyError,ValueError):continue
                if m>0 and v>0 and math.isfinite(m/v):pairs.append((r["time"],m/v))
            if not pairs:raise Unavailable("MVRV components unavailable")
            date,value=max(pairs)
            out[asset]={"mvrv":value,"period":date,"first_seen_at":now_utc().isoformat(),"basis":"REAL_MARKET_CAP_DIV_REALIZED_CAP_CURRENT_VINTAGE","source":url}
        except (Unavailable,TypeError,ValueError,KeyError) as e:
            try:out[asset]=archived_mvrv(asset,budget,now)
            except (Unavailable,TypeError,ValueError,KeyError,IndexError) as fallback:
                out[asset]={"status":"UNAVAILABLE","reason":str(e),"fallback_reason":str(fallback)}
                if asset=="BTC":
                    try:out[asset]=blockchain_mvrv(budget,now)
                    except (Unavailable,ValueError,TypeError,KeyError,UnicodeError) as third:out[asset]["summary_reason"]=str(third)
    return out
