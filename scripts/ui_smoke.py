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

from ui_fixtures import state, fake_urlopen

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
