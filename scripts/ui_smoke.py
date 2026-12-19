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
        if page=="Plan ve risk":
            def set_num(name,value):
                next(x for x in at.number_input if x.label==name).set_value(value)
            set_num("Mevcut equity (açık K/Z dahil)",100000.)
            set_num("İşlem risk bütçesi (%)",1.)
            next(x for x in at.button if x.label=="Hesapla").click().run();check(at)
            assert any("Üst miktar sınırı" in m.value for m in at.markdown)
            at.radio(key="calc_mode").set_value("Fon / challenge").run();check(at)
            for name,value in [("Mevcut equity (açık K/Z dahil)",100000.),("İşlem risk bütçesi (%)",1.),("Başlangıç fon büyüklüğü",100000.),("Mevcut bakiye (kapanmış sonuçlar)",100000.),("Firmanın gün başı referans bakiyesi / equity",100000.),("Azami günlük zarar (boş = kural yok)",5000.),("Azami toplam zarar",10000.),("Kâr hedefi (başlangıca ek)",10000.)]:
                set_num(name,value)
            next(x for x in at.button if x.label=="Hesapla").click().run();check(at)
            assert any("Kalan net kâr" in m.value for m in at.markdown)
        if page=="Makro / haber":
            assert len(at.dataframe)==2
            assert any("apex-days" in m.value and m.value.count('class="apex-day ')==16 for m in at.markdown)
            assert any("asset-chip high" in m.value and "USD" in m.value for m in at.markdown)
            at.selectbox(key="density_asset").select("BTC").run();check(at)
            assert any("apex-day indirect" in m.value for m in at.markdown)

            usd=at.dataframe[0].value
            assert len(set(usd["Gün"]))==16
            assert any("CPI" in x for x in usd["Olay / haber"])
            assert any("USD bağlantısı" in x for x in at.dataframe[1].value["Uyarı"])
            at.selectbox(key="event_asset").select("Tümü").run();check(at)
            assert len(at.dataframe)==8
        if page=="Akış ve korelasyon":
            assert any("Yön hipotezi" in m.value for m in at.markdown)
            assert any("↑ Yükseliş" in m.value and "Güçlü" in m.value for m in at.markdown)
            at.selectbox(key="flow_asset").select("XAU").run();check(at)
            at.selectbox(key="corr_asset").select("BTC").run();check(at)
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
