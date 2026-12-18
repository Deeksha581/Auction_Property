"""
Run this once after first deploy to install Playwright's Chromium browser.
  python scripts/install_playwright.py
Or add to Render build command:
  pip install -r requirements.txt && python scripts/install_playwright.py && python -m scripts.seed_db
"""
import subprocess, sys

result = subprocess.run(
    [sys.executable, "-m", "playwright", "install", "chromium", "--with-deps"],
    capture_output=False,
)
sys.exit(result.returncode)
