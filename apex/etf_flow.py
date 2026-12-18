"""Rounded published ETF flows; no assumption of investor-level capital movement."""
import math,re
import pandas as pd
from .calendar_extra import rows
from .data import now_utc,Unavailable

def parse_total(html,asset,now):
    name={"BTC":"Bitcoin","ETH":"Ethereum"}[asset]
    from html import unescape
    text=" ".join(unescape(re.sub(r"<[^>]*>"," ",html)).split())
    if not re.search(name+r"\s+ETF Flow\s*\(US\$m\)",text,re.I):raise ValueError("flow identity or units")
    index=None;total_header=None;records={}
    for row in rows(html):
        if "Total" in row and not re.fullmatch(r"\d{1,2} [A-Za-z]{3} \d{4}",row[0]) and row[0]!="Total":
            if row.count("Total")!=1:raise ValueError("duplicate total")
            total_header=row.index("Total")
            if "IBIT" in row or "ETHA" in row:index=total_header
            continue
        if total_header is not None and ("IBIT" in row or "ETHA" in row):
            expected={"BTC":"IBIT","ETH":"ETHA"}[asset]
            if expected not in row or len(row) not in (total_header,total_header+1):raise ValueError("flow header mismatch")
            index=total_header;continue
        if index is None or len(row)<=index or not re.fullmatch(r"\d{1,2} [A-Za-z]{3} \d{4}",row[0]):continue
        date=pd.Timestamp(row[0]).date()
        if date>=now.tz_convert("America/New_York").date() or date.weekday()>=5 or (now.date()-date).days>14:continue
        values=row[1:index+1]
        if any(not re.fullmatch(r"(?:\([\d,]+(?:\.\d+)?\)|-?[\d,]+(?:\.\d+)?)",v) for v in values):continue
        nums=[float(x.replace(",","").replace("(","-").replace(")","")) for x in values]
        if len(nums)<3 or not all(math.isfinite(x) for x in nums) or abs(sum(nums[:-1])-nums[-1])>.11*len(nums):continue
        if date in records and records[date]!=nums[-1]:raise ValueError("conflicting flow day")
        records[date]=nums[-1]
    if not records:raise ValueError("complete rounded flow row unavailable")
    day=max(records)
    if (now.date()-day).days>7:raise ValueError("stale flow")
    return {"period":str(day),"net_usd_millions":records[day],"basis":"PUBLISHER_ROUNDED_COMPLETED_PRIOR_DAY_NOT_INDEPENDENTLY_CORROBORATED"}

def collect(budget,now):
    out={}
    for asset in ("BTC","ETH"):
        url="https://farside.co.uk/"+asset.lower()+"/"
        try:
            result=parse_total(budget.read(url).decode("utf-8-sig"),asset,now)
            out[asset]={**result,"source":url,"first_seen_at":now_utc().isoformat(),"status":"OBSERVED"}
        except (Unavailable,ValueError,TypeError,KeyError,UnicodeError) as e:out[asset]={"status":"UNAVAILABLE","reason":str(e)}
    return out
