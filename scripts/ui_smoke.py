"""Deterministic UI smoke test. Synthetic fixtures, never production evidence."""
import io
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import json
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
import streamlit as st
import pandas as pd

now=datetime.now(timezone.utc).isoformat()
test_row={"asset":"BTC","data":{"provider":"test","instrument":"BTCUSDT","kind":"crypto_spot","frame":"1h","last_closed":now},
          "context":{"reference_price":100.0,"regime":"trend","return_5_bars":.01,"atr":1.3,"volatility_ratio":1.2},
          "decision":{"status":"WAIT","blockers":["NO_INDEPENDENT_ACCEPTANCE"],"signal_permission":False},
          "plan":{"direction":"LONG","entry":100,"stop":90,"target":120}}
cell={"measured":8,"status":"MEASURED","data":{"instrument":"BTCUSDT","provider":"test","bars":700,"from":now,"last_closed":now},
      "champion":{"normal_cost_oos":{"net_return":.01,"max_drawdown":-.02},"timing_diagnostics":{"by_entry_time":[{"entry_bucket":"Monday","trades":3,"mean_r":.3}]}}}
state={"latest.json":{"observed_at":now,"health":{"available":1},"assets":[test_row],
        "forward_monitor":{"BTC|BTCUSDT|test|1h":{"approval":False,"category":"shadow","independent_evidence":{"days_since_lock":1,"required_days":90,"required_trades":30,"independently_corroborated":0,"settled_first_seen":0}}},
        "cross_market":{"pairs":[{"a":"BTC","b":"ETH","correlation":.8,"observations":120}]},
        "intelligence":{"calendar":{"status":"PARTIAL","events":[{"event":"CPI","release_at":now,"assets":["ALL"],"source":"https://www.bls.gov/"}]},
        "macro":{"DGS2":{"value":4.1,"period":"2026-01-01"}},"etf_flows":{"BTC":{"net_usd_millions":-2,"period":"2026-01-01"}},
        "news":[{"title":"Test headline","published_at":now,"source":"https://www.bls.gov/","assets":["ALL"]}],
        "derivatives":{"BTC":{"values":{"funding":{"value":.00001,"venue":"test"},"open_interest":{"value":100,"venue":"test"}}}}}},
       "research.json":{"observed_at":now,"cells":{"BTC|BTCUSDT|test|1h":cell,"BTC|OTHER|test2|1h":cell}},
       "archive_latest.json":{"status":"UNAVAILABLE"},
       "operations.json":{"modes":{"market":{"status":"OBSERVED","trigger":"schedule","run_id":"123","observed_at":now}}}}

def fake_urlopen(req,**kw):
    return io.BytesIO(json.dumps(state[req.full_url.rsplit("/",1)[-1]]).encode())

def check(at):
    assert not at.exception, at.exception

with patch("urllib.request.urlopen",side_effect=fake_urlopen):
    at=AppTest.from_file(str(ROOT/"app.py"),default_timeout=45).run();check(at)
    assert any("1/49" in m.value for m in at.markdown)
    assert any("Bağımsız onay" in m.value for m in at.markdown)
    for page in ("Varlık grafiği","Plan ve risk","Makro / haber","Akış ve korelasyon","Araştırma","Sistem"):
        at.selectbox(key="nav").select(page).run();check(at)
        if page=="Araştırma":
            at.selectbox(key="research_frame").select("1h").run();check(at)
        print("PASS:",page)

# Unavailable and stale state must render without a crash or a fresh label.
st.cache_data.clear()
with patch("urllib.request.urlopen",side_effect=OSError("test outage")):
    at=AppTest.from_file(str(ROOT/"app.py"),default_timeout=45).run();check(at)
    assert any("Güncel işlem planı olarak kullanma" in w.value for w in at.warning)
    for page in ("Varlık grafiği","Plan ve risk","Makro / haber","Akış ve korelasyon","Araştırma","Sistem"):
        at.selectbox(key="nav").select(page).run();check(at)
st.cache_data.clear()
state["latest.json"]["observed_at"]=(datetime.now(timezone.utc)-timedelta(hours=2)).isoformat()
with patch("urllib.request.urlopen",side_effect=fake_urlopen):
    at=AppTest.from_file(str(ROOT/"app.py"),default_timeout=45).run();check(at)
    assert any("Güncel işlem planı olarak kullanma" in w.value for w in at.warning)
    assert any("Eski / eksik gözlem" in m.value for m in at.markdown)
print("PASS: missing/stale snapshots; deduplicated coverage")
