"""Capture README screenshots of the running app with Playwright.

Prerequisites: backend + frontend running (e.g. docker compose up) and
    pip install playwright && playwright install chromium
Usage:
    python scripts/take_screenshots.py --base http://localhost:8080 --out ../screenshots
"""
import argparse
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGES = [
    ("01_executive_overview", "/", "admin"),
    ("02_sales_analytics", "/sales", "admin"),
    ("03_customer_analytics", "/customers", "admin"),
    ("04_inventory_operations", "/inventory", "admin"),
    ("05_forecasting_anomalies", "/forecasting", "admin"),
    ("06_recommendations", "/recommendations", "admin"),
    ("07_data_management", "/data", "admin"),
    ("08_reports", "/reports", "admin"),
    ("09_manager_view", "/", "manager"),
]


def login(page, base, email, password):
    page.goto(f"{base}/")
    page.fill("#email", email)
    page.fill("#password", password)
    page.click("button:has-text('Sign in')")
    page.wait_for_selector("text=Executive Overview", timeout=20000)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8080")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "screenshots"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    creds = {
        "admin": (os.getenv("SEED_ADMIN_EMAIL", "admin@bizintel.local"), os.getenv("SEED_ADMIN_PASSWORD", "Admin@12345")),
        "manager": (os.getenv("SEED_MANAGER_EMAIL", "manager@bizintel.local"), os.getenv("SEED_MANAGER_PASSWORD", "Manager@12345")),
    }
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for role in ("admin", "manager"):
            ctx = browser.new_context(viewport={"width": 1600, "height": 1000}, device_scale_factor=1)
            page = ctx.new_page()
            login(page, args.base, *creds[role])
            for name, path, r in PAGES:
                if r != role:
                    continue
                page.goto(f"{args.base}{path}")
                page.wait_for_load_state("networkidle")
                page.wait_for_timeout(1500)  # let charts animate in
                if path == "/reports":
                    page.click("button:has-text('Preview')")
                    page.wait_for_selector("text=Preview", timeout=20000)
                    page.wait_for_timeout(1500)
                if path == "/data":
                    page.click("td:has-text('seed')")  # open the run's file report and log
                    page.wait_for_timeout(1500)
                page.screenshot(path=str(out / f"{name}.png"), full_page=True)
                print("saved", name)
            ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
