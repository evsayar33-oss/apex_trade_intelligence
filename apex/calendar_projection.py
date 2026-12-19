"""Versioned read-only calendar projection; independent of cached legacy table renderer."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from .dashboard import timestamp
from .terminal_tables import event_rows, classify_event, USD_CHANNELS
from .terminal_visuals import impact_profile

def calendar_tables(events,news,zone,reference=None):
    """Today through +15 calendar days inclusive, in selected timezone.
    Future news is not a forecast; exclude impossible future publication timestamps.
    """
    from .config import ASSETS
    ref=(reference or datetime.now(timezone.utc)).astimezone(ZoneInfo(zone))
    days=[(ref.date()+timedelta(days=n)).isoformat() for n in range(16)]
    output={key:[] for key in ("USD",*ASSETS)}
    seen={key:set() for key in output}
    excluded=0
    for kind,records,key in (("Takvim",events,"release_at"),("Haber",news,"published_at")):
        for record in records:
            dt=timestamp(record.get(key))
            if dt is None or (kind=="Haber" and dt>ref): continue
            if dt.astimezone(ref.tzinfo).date().isoformat() not in days: continue
            row=event_rows([record] if kind=="Takvim" else [],[record] if kind=="Haber" else [],zone,ref)[0]
            if kind=="Takvim":
                code=record.get("event")
                readable={"CPI":"ABD TÜFE (CPI)","PPI":"ABD ÜFE (PPI)","NFP":"ABD istihdam (NFP)",
                          "FOMC":"Fed faiz kararı (FOMC)","EIA_WPSR":"EIA haftalık petrol stokları"}
                if code in readable: row["Olay / haber"]=readable[code]+(" · "+record["period"] if record.get("period") else "")
                elif code=="BEA_RELEASE":
                    title=str(record.get("title",""))
                    if "personal income and outlays" in title.lower(): row["Olay / haber"]="ABD kişisel gelir ve harcamalar (PCE) · "+title
                    elif "gdp" in title.lower(): row["Olay / haber"]="ABD büyüme (GDP) · "+title
            usd,direct=classify_event(record,kind)
            if not usd and not direct:
                excluded+=1
                continue
            profile=impact_profile(record,kind,usd,direct)
            identity=(kind,dt.isoformat(),str(record.get("event","")),str(record.get("title","")),str(record.get("period","")))
            if usd and identity not in seen["USD"]:
                seen["USD"].add(identity)
                output["USD"].append({**row,**profile,"Etki önceliği":profile["Etki öncelikleri"].get("USD","Belirsiz"),"Etki kanalı":"USD / ABD makro"})
            for a in ASSETS:
                if a not in direct and not usd: continue
                if identity in seen[a]: continue
                seen[a].add(identity)
                channel="Kaynak / varlık bağlantısı" if a in direct else ""
                if usd: channel=(channel+" · " if channel else "")+USD_CHANNELS[a]
                output[a].append({**row,**profile,"Etki önceliği":profile["Etki öncelikleri"].get(a,"Belirsiz"),"Etki kanalı":channel,"Uyarı":("⚠ USD bağlantısı · " if usd else "")+row["Uyarı"]})
    for key,rows in output.items():
        existing={row["Gün"] for row in rows}
        rows.extend({"Gün":day,"Saat":"—","Tür":"—","Uyarı":"Kayıt yok","Varlık":"—","Olay / haber":"—","Kaynak":None,"Etki kanalı":"—"} for day in days if day not in existing)
        rows.sort(key=lambda r:(r["Gün"],r["Saat"],r["Tür"],r["Olay / haber"]))
    return days,output,excluded

