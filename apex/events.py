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
    "PPI":("Producer Price Index","https://www.bls.gov/schedule/news_release/ppi.htm")}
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
                if now<=date<=now+pd.Timedelta(days=45):
                    items.append({"event":key,"period":period,"release_at":date.isoformat(),"source":url,"basis":"OFFICIAL_BLS_SCHEDULE","assets":["ALL"]})
        except (Unavailable,ValueError,UnicodeError) as e:errors[key]=str(e)
    # Pinned Tier1 reviewed policy dates; time convention is indicative, not a live schedule verification.
    for day in FOMC_DATES:
        date=pd.Timestamp(day+" 14:00",tz="America/New_York").tz_convert("UTC")
        if now<=date<=now+pd.Timedelta(days=45):
            items.append({"event":"FOMC","release_at":date.isoformat(),"source":"https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm","basis":"PINNED_DATE_EXPECTED_CLOCK_VERIFY_OFFICIAL","assets":["ALL"]})
    return {"status":"PARTIAL" if items else "UNAVAILABLE","events":sorted(items,key=lambda x:x["release_at"]),"errors":errors,
            "reason":"BLS and pinned FOMC only; EIA/BEA/unplanned events not comprehensively verified"}

COT_CODES={"XAU":"088691","XAG":"084691"}
def positioning(budget,now):
    out={}
    for asset,code in COT_CODES.items():
        try:
            url="https://publicreporting.cftc.gov/resource/6dca-aqww.json?"+urlencode({
                "$where":f"cftc_contract_market_code='{code}'","$order":"report_date_as_yyyy_mm_dd DESC","$limit":"3"})
            rows=budget.json(url);r=rows[0];oi=float(r["open_interest_all"])
            if oi<=0:raise Unavailable("invalid OI")
            val=(float(r["noncomm_positions_long_all"])-float(r["noncomm_positions_short_all"]))/oi
            if not math.isfinite(val):raise Unavailable("nonfinite COT")
            out[asset]={"position_date":r["report_date_as_yyyy_mm_dd"],"spec_net_oi_fraction":val,"first_seen_at":now_utc().isoformat(),
                        "source":url,"basis":"FIRST_OBSERVED_COT_NOT_RELEASE_CLOCK_OR_CAPITAL_FLOW"}
        except (Unavailable,TypeError,ValueError,KeyError,IndexError) as e:out[asset]={"status":"UNAVAILABLE","reason":str(e)}
    return out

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
        except (Unavailable,TypeError,ValueError,KeyError) as e:out[asset]={"status":"UNAVAILABLE","reason":str(e)}
    return out
