"""Optional origin-specific observations. Never persist URLs with credentials."""
import os, math
from urllib.parse import urlencode
import pandas as pd
from .data import now_utc

def official(budget,now):
    day=(now-pd.Timedelta(days=1)).date().isoformat()
    result={}
    for name in ("CPIAUCSL","PAYEMS","PCEPI","WCESTUS1"):
        oil=name=="WCESTUS1"
        key=os.getenv("EIA_API_KEY" if oil else "FRED_API_KEY")
        if not key:
            result[name]={"status":"KEY_MISSING"}
            continue
        try:
            if oil:
                base="https://api.eia.gov/v2/seriesid/PET.WCESTUS1.W/"
                params={"length":8,"sort[0][column]":"period","sort[0][direction]":"desc"}
            else:
                base="https://api.stlouisfed.org/fred/series/observations"
                params=dict(series_id=name,file_type="json",realtime_start=day,realtime_end=day,sort_order="desc",limit=8)
            obj=budget.json(base+"?"+urlencode(dict(params,api_key=key)))
            if not oil and (obj.get("realtime_start")!=day or obj.get("realtime_end")!=day):
                raise ValueError()
            rows=obj["response"]["data"] if oil else obj["observations"]
            points={}
            for r in rows:
                date=pd.Timestamp(r["period" if oil else "date"]).date()
                if date>pd.Timestamp(day).date() or r.get("value") in (None,"."):continue
                if oil and r.get("series","WCESTUS1")!="WCESTUS1":raise ValueError()
                value=float(r["value"])
                if not math.isfinite(value) or value<=0 or date in points:raise ValueError()
                points[date]=value
            a,b=sorted(points,reverse=True)[:2]
            if (now.date()-a).days>(16 if oil else 90):raise ValueError()
            if oil and (a-b).days!=7:raise ValueError()
            if not oil and (a.year-b.year)*12+a.month-b.month!=1:raise ValueError()
            result[name]={"status":"OBSERVED","period":str(a),"value":points[a],"change":points[a]-points[b],
                "source":base,"vintage_day":None if oil else day,"first_seen_at":now_utc().isoformat(),
                "basis":"US_WEEKLY_STOCKS_THOUSAND_BARRELS" if oil else "ALFRED_DAY_NOT_INTRADAY_CONSENSUS"}
        except Exception:
            result[name]={"status":"UNAVAILABLE_OR_INVALID"}
    key=os.getenv("FRED_API_KEY")
    if key:
        try:
            base="https://api.stlouisfed.org/fred/series/observations"
            params=dict(series_id="GDPNOW",file_type="json",realtime_start=day,realtime_end=day,sort_order="desc",limit=4)
            obj=budget.json(base+"?"+urlencode(dict(params,api_key=key)))
            if obj.get("realtime_start")!=day or obj.get("realtime_end")!=day:raise ValueError()
            period=pd.Timestamp(day).to_period("Q")
            data=[r for r in obj["observations"] if pd.Timestamp(r["date"]).to_period("Q")==period and r["value"]!="."]
            if len(data)!=1:raise ValueError()
            value=float(data[0]["value"])
            if not math.isfinite(value) or abs(value)>100:raise ValueError()
            result["GDPNOW"]={"status":"OBSERVED","period":str(period),"value":value,"source":base,"vintage_day":day,
                              "basis":"ATLANTA_FED_MODEL_NOWCAST_NOT_MARKET_CONSENSUS","first_seen_at":now_utc().isoformat()}
        except Exception:result["GDPNOW"]={"status":"UNAVAILABLE_OR_INVALID"}
    else:result["GDPNOW"]={"status":"KEY_MISSING"}
    return result
