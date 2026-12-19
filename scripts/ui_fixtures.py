"""Synthetic UI-only state. Never used by the production app."""
import io
import json
from datetime import datetime, timezone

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

state["regime_monitor.json"]={"observed_at":now,"trigger":"schedule","run_id":"123","history":[],
    "hourly":{"BTC":{"status":"OBSERVED","data":{**test_row["data"],"observed_at":now},"stress":{"rank":88,"n":100},"pressure":{"rank":22,"n":100},"regime":"stress"}},
    "daily":{}}
state["regime_monitor.json"]["hourly"]["BTC"]["outlook"]={"1h":{"version":"outlook-v1","status":"RESEARCH_ESTIMATE","direction":"up","move_level":"high","relative":1.5,"median_pct":.8,"lower_price":98,"upper_price":102,"anchor":now,"n":200,"test_hits":32,"test_n":40}}
def fake_urlopen(req,**kw):
    if "/actions/runs?" in req.full_url:
        return io.BytesIO(json.dumps({"workflow_runs":[{"name":"APEX CI","created_at":now,"event":"push","head_branch":"main","conclusion":"failure","html_url":"https://github.com/example/example/actions/runs/1"}]}).encode())
    if "/issues?" in req.full_url:
        return io.BytesIO(json.dumps([{"number":4,"title":"Test issue","updated_at":now,"labels":[],"html_url":"https://github.com/example/example/issues/4"}]).encode())
    return io.BytesIO(json.dumps(state[req.full_url.rsplit("/",1)[-1]]).encode())

