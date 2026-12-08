"""Screenshot the running Streamlit dashboard for the deck (final/shots/dashboard_live.png).

    .venv/bin/python final/shoot_dashboard.py [--url http://localhost:8501]

Needs the dashboard running (`streamlit run app/streamlit_app.py`) and Atlas reachable.
"""
import argparse
import os

from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("--url", default="http://localhost:8501")
a = ap.parse_args()
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots")
os.makedirs(OUT, exist_ok=True)

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1500, "height": 1080}, device_scale_factor=2, color_scheme="light")
    pg.goto(a.url)
    pg.get_by_text("Airports with FAA programs now").wait_for(timeout=60000)
    pg.wait_for_timeout(6000)  # map tiles and tables
    pg.locator("[data-testid=stDecoration]").evaluate("e => e.remove()") if pg.locator("[data-testid=stDecoration]").count() else None
    pg.screenshot(path=os.path.join(OUT, "dashboard_live.png"), full_page=False)
    b.close()
print("wrote final/shots/dashboard_live.png")
