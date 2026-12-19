"""Real-browser layout checks with explicitly synthetic state; no provider calls."""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen
from ui_fixtures import fake_urlopen

ROOT=Path(__file__).resolve().parents[1]
BASE="http://127.0.0.1:8765"

def serve():
    from streamlit.web import cli
    import urllib.request
    original=urllib.request.urlopen
    def read(req,*args,**kwargs):
        if getattr(req,"full_url","").startswith(("https://raw.githubusercontent.com/evsayar33-oss/apex_trade_intelligence/state/","https://api.github.com/repos/evsayar33-oss/apex_trade_intelligence/")):
            return fake_urlopen(req,**kwargs)
        return original(req,*args,**kwargs)
    with patch("urllib.request.urlopen",side_effect=read):
        sys.argv=["streamlit","run",str(ROOT/"app.py"),"--server.address=127.0.0.1","--server.port=8765","--server.headless=true","--browser.gatherUsageStats=false"]
        cli.main()

def check():
    from playwright.sync_api import sync_playwright
    out=ROOT/"ui-proof";out.mkdir(exist_ok=True)
    env=dict(os.environ,PYTHONUNBUFFERED="1")
    proc=subprocess.Popen([sys.executable,__file__,"serve"],cwd=ROOT,env=env)
    try:
        for _ in range(60):
            try:
                with urlopen(BASE+"/_stcore/health",timeout=1) as r:
                    if r.status==200: break
            except OSError: time.sleep(.5)
        else: raise RuntimeError("Streamlit did not start")
        with sync_playwright() as pw:
            chrome=shutil.which("google-chrome") or shutil.which("chromium")
            browser=pw.chromium.launch(executable_path=chrome,args=["--no-sandbox"]) if chrome else pw.chromium.launch(args=["--no-sandbox"])
            for width,height,cols in [(390,844,2),(1280,920,4)]:
                page=browser.new_page(viewport={"width":width,"height":height},device_scale_factor=1)
                page.goto(BASE,wait_until="domcontentloaded")
                page.locator(".apex-card").first.wait_for(timeout=45000)
                page.locator(".apex-grid.assets .apex-card").nth(6).wait_for(timeout=30000)
                assert page.locator(".apex-grid.assets").evaluate("(el)=>getComputedStyle(el).gridTemplateColumns.split(' ').length")==cols
                assert page.locator(".apex-card").evaluate_all("(els)=>els.every(e=>e.getBoundingClientRect().right<=innerWidth+1 && e.getBoundingClientRect().left>=-1)")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
                page.locator("[data-testid=stPlotlyChart]").first.wait_for(timeout=30000)
                page.screenshot(path=str(out/f"synthetic-home-{width}.png"),full_page=True)
                # Selectbox is the first navigation control; use accessible options.
                if width==390:
                    for name,heading in [("Akış ve korelasyon",None),("Araştırma","Tarihsel araştırma kapsamı"),("Makro / haber","Ekonomik takvim"),("Sistem","GitHub Actions — son 30 çalışma"),("Plan ve risk","Manuel risk hesabı")]:
                        page.get_by_role("combobox").first.click()
                        page.get_by_role("option",name=name,exact=True).click()
                        if heading:
                            page.get_by_text(heading,exact=True).wait_for(timeout=30000)
                        assert page.locator("[data-testid=stException]").count()==0
                        if name=="Akış ve korelasyon":
                            page.get_by_role("tab",name="Akış",exact=True).click()
                            flow_panel=page.get_by_role("tabpanel",name="Akış")
                            flow_panel.get_by_text("Hareket beklentisi",exact=True).wait_for(timeout=30000)
                            assert flow_panel.locator(".apex-matrix").count()==1
                            page.screenshot(path=str(out/"synthetic-mobile-flow.png"),full_page=True)
                            page.get_by_role("tab",name="Korelasyon",exact=True).click()
                            correlation_panel=page.get_by_role("tabpanel",name="Korelasyon")
                            correlation_panel.get_by_text("Varlık korelasyonu",exact=True).wait_for(timeout=30000)
                            correlation_panel.get_by_text("Hareket beklentisi",exact=True).wait_for(timeout=30000)
                            assert correlation_panel.locator(".apex-matrix").count()==1
                            page.screenshot(path=str(out/"synthetic-mobile-correlation.png"),full_page=True)
                        if name=="Makro / haber":
                            page.get_by_text("USD — Dolar takvimi ve haberleri",exact=True).wait_for(timeout=30000)
                            page.get_by_text("Varlığa özel takvim ve haberler",exact=True).wait_for(timeout=30000)
                            page.locator(".apex-day").nth(15).wait_for(timeout=30000)
                            assert page.locator(".apex-days").evaluate("(el)=>getComputedStyle(el).gridTemplateColumns.split(' ').length")==4
                            assert page.locator(".apex-event").first.is_visible()
                            assert page.locator(".apex-matrix").count()==4
                            assert page.locator(".apex-day,.apex-event").evaluate_all("(els)=>els.every(e=>e.getBoundingClientRect().right<=innerWidth+1 && e.getBoundingClientRect().left>=-1)")
                            page.screenshot(path=str(out/"synthetic-mobile-calendar.png"),full_page=True)
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
                    page.screenshot(path=str(out/"synthetic-mobile-risk.png"),full_page=True)
                if width==1280:
                    page.get_by_role("combobox").first.click()
                    page.get_by_role("option",name="Makro / haber",exact=True).click()
                    page.locator(".apex-day").nth(15).wait_for(timeout=30000)
                    assert page.locator(".apex-days").evaluate("(el)=>getComputedStyle(el).gridTemplateColumns.split(' ').length")==8
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
                    page.screenshot(path=str(out/"synthetic-desktop-calendar.png"),full_page=True)
                print(f"PASS: {width}px responsive layout, {cols} columns")
                page.close()
            browser.close()
    finally:
        proc.terminate()
        try: proc.wait(timeout=10)
        except subprocess.TimeoutExpired: proc.kill()

if __name__=="__main__":
    serve() if sys.argv[-1]=="serve" else check()
