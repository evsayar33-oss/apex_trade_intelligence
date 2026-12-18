"""Optional Telegram: only persistent materially degraded data coverage; no routine status."""
import os,json
from urllib.request import Request,urlopen
from urllib.parse import urlencode

def assess(state,health,now):
    current=tuple(health.get("missing",[]))
    old=state.get("alert_health",{})
    count=old.get("count",0)+1 if current and list(current)==old.get("missing") else int(bool(current))
    new={"missing":list(current),"count":count,"sent_for":old.get("sent_for") if current else None}
    state["alert_health"]=new
    if count==2 and len(current)>=2 and new["sent_for"]!=list(current):
        return {"message":"APEX: iki ardışık gözlemde veri eksik: "+", ".join(current)+". Emir yok.","fingerprint":list(current),"at":now.isoformat()}
    return None

def send(message):
    token=os.environ.get("TELEGRAM_BOT_TOKEN");chat=os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:return False
    # Exception messages intentionally omit URL/token.
    try:
        req=Request("https://api.telegram.org/bot"+token+"/sendMessage",data=urlencode({"chat_id":chat,"text":message}).encode())
        with urlopen(req,timeout=10) as r:return bool(json.loads(r.read(65536)).get("ok"))
    except Exception:return False
