"""
Foreclosure Portal Sync Worker
================================
Logs into the foreclosure website using credentials from .env,
scrapes new/updated Bengaluru listings, upserts them into our DB,
and broadcasts ticker_update over WebSocket.

SETUP (in .env):
  FORECLOSURE_LOGIN_URL=https://your-foreclosure-site.com/login
  FORECLOSURE_EMAIL=your@email.com
  FORECLOSURE_PASSWORD=yourpassword
  FORECLOSURE_SYNC_INTERVAL_MINUTES=60

HOW IT WORKS:
  1. Logs in with httpx session (cookie-based) or Playwright (JS-heavy sites)
  2. Fetches the listings/search page filtered for Bengaluru
  3. Normalises each listing into BidBengaluru's schema
  4. Upserts by notice_code — only saves new or changed listings
  5. Marks sold/expired listings automatically
  6. Broadcasts WebSocket event so ticker updates live

TO RUN MANUALLY:
  python -m server.workers.foreclosure_sync

TO RUN ONCE (dry-run, no DB writes):
  python -m server.workers.foreclosure_sync --dry-run

REPLACE WITH REAL SCRAPER:
  See _fetch_listings_httpx() and _parse_listing_row() below.
  When you give the site URL, uncomment and adapt those functions.
"""

import argparse
import hashlib
import json
import logging
import os
import re
import time
from datetime import datetime, timezone
from typing import Optional

from server.config import settings
from server.db import get_conn
from server.routes.listings import _infer_zone_key

# ── Logging ───────────────────────────────────────────────────────────────────
log_path = settings.LOGS_DIR / "app.log"
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(str(log_path), encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("foreclosure_sync")


# ── Main sync entry ───────────────────────────────────────────────────────────

def run_sync(dry_run: bool = False, ws_broadcast_fn=None):
    """
    Main sync function. Called by the scheduled worker or admin trigger.
    ws_broadcast_fn: optional async callable(dict) for WebSocket broadcast.
    """
    if not settings.FORECLOSURE_LOGIN_URL:
        logger.warning("FORECLOSURE_LOGIN_URL not set — sync skipped. Add to .env.")
        return {"status": "skipped", "reason": "FORECLOSURE_LOGIN_URL not configured"}

    if not settings.FORECLOSURE_EMAIL or not settings.FORECLOSURE_PASSWORD:
        logger.warning("FORECLOSURE_EMAIL / FORECLOSURE_PASSWORD not set — sync skipped.")
        return {"status": "skipped", "reason": "Credentials not configured"}

    logger.info(f"Starting foreclosure sync (dry_run={dry_run})")
    start = time.time()

    try:
        raw_listings = _fetch_listings(
            settings.FORECLOSURE_LOGIN_URL,
            settings.FORECLOSURE_EMAIL,
            settings.FORECLOSURE_PASSWORD,
        )
        logger.info(f"Fetched {len(raw_listings)} raw listings from portal")
    except Exception as e:
        logger.error(f"Fetch failed: {e}")
        return {"status": "error", "reason": str(e)}

    new_count = 0
    updated_count = 0
    sold_count = 0
    ticker_items = []

    for raw in raw_listings:
        try:
            normalized = _normalize(raw)
            if not normalized:
                continue

            result = _upsert_listing(normalized, dry_run)

            if result == "new":
                new_count += 1
                ticker_items.append(normalized)
            elif result == "updated":
                updated_count += 1
                ticker_items.append(normalized)
            elif result == "sold":
                sold_count += 1
        except Exception as e:
            logger.warning(f"Row error: {e} — raw={str(raw)[:120]}")

    elapsed = round(time.time() - start, 2)
    summary = {
        "status": "ok",
        "dry_run": dry_run,
        "new": new_count,
        "updated": updated_count,
        "sold_marked": sold_count,
        "total_fetched": len(raw_listings),
        "elapsed_seconds": elapsed,
    }
    logger.info(f"Sync complete: {summary}")

    # Audit log entry
    if not dry_run:
        _write_audit(summary)

    # WebSocket broadcast for ticker
    if ticker_items and ws_broadcast_fn:
        try:
            import asyncio
            import threading
            # We are in a daemon thread — schedule on the running event loop safely
            try:
                loop = asyncio.get_event_loop()
            except RuntimeError:
                loop = None

            payload = {
                "type": "ticker_update",
                "new": new_count,
                "updated": updated_count,
                "items": [_to_ticker(t) for t in ticker_items[:10]],
            }

            if loop and loop.is_running():
                asyncio.run_coroutine_threadsafe(ws_broadcast_fn(payload), loop)
            else:
                logger.info("WS broadcast skipped — no running event loop in this thread")
        except Exception as e:
            logger.warning(f"WS broadcast failed: {e}")

    return summary


# ── Fetch listings from foreclosure portal ────────────────────────────────────

def _fetch_listings(login_url: str, email: str, password: str) -> list:
    """
    Logs in and fetches listings.

    ══════════════════════════════════════════════════════════════
    HOW TO REPLACE WITH YOUR REAL FORECLOSURE SITE:
    ══════════════════════════════════════════════════════════════

    OPTION A — Simple form-based login (most bank/SARFAESI portals):
    ───────────────────────────────────────────────────────────────
    import httpx

    with httpx.Client(follow_redirects=True, timeout=30) as client:
        # 1. GET the login page (may set CSRF token / cookies)
        login_page = client.get(login_url)

        # 2. Extract CSRF token if present
        csrf = re.search(r'csrf[_-]token["\s]+value="([^"]+)"', login_page.text)
        csrf_token = csrf.group(1) if csrf else ""

        # 3. POST credentials
        resp = client.post(login_url, data={
            "email": email,
            "password": password,
            "_token": csrf_token,   # adjust field names for your site
        })

        # 4. Fetch the Bengaluru listings page
        listings_url = login_url.replace("/login", "/properties?city=bengaluru")
        page = client.get(listings_url)

        # 5. Parse and return
        return _parse_html_listings(page.text)

    OPTION B — JavaScript-heavy site (use Playwright):
    ───────────────────────────────────────────────────
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(login_url)
        page.fill('input[name="email"]', email)
        page.fill('input[name="password"]', password)
        page.click('button[type="submit"]')
        page.wait_for_load_state("networkidle")

        # Navigate to listings
        page.goto(login_url.replace("/login", "/auctions?city=bengaluru"))
        page.wait_for_selector(".listing-card", timeout=10000)
        html = page.content()
        browser.close()
        return _parse_html_listings(html)

    ══════════════════════════════════════════════════════════════
    For now returns DEMO data so the ticker and DB upsert work.
    Replace the return statement below once you provide the URL.
    ══════════════════════════════════════════════════════════════
    """
    logger.info(f"Connecting to: {login_url}")
    logger.info("NOTE: Real scraper stub — returns demo data until site URL is configured.")

    # ── DEMO DATA — replace with real scraped rows ────────────────────────────
    return [
        {
            "notice_code":   "FC-BLR-D001",
            "bank_name":     "Demo Bank (Foreclosure Import)",
            "title":         "2 BHK Flat — Whitefield, Bengaluru",
            "locality":      "Whitefield",
            "property_type": "flat_apartment",
            "structure":     "2 BHK · 1,100 Sq. Ft.",
            "facing":        "East",
            "base_price":    9500000,
            "emd_amount":    950000,
            "auction_date":  "15 Jan 2027",
            "apply_by":      "13 Jan 2027",
            "status":        "Live Bidding",
            "move_type":     "non_moveable",
            "asset_group":   "residential",
        },
        {
            "notice_code":   "FC-BLR-D002",
            "bank_name":     "Demo Bank (Foreclosure Import)",
            "title":         "Agricultural Land — Devanahalli, Bengaluru",
            "locality":      "Devanahalli Town",
            "property_type": "agricultural_land",
            "structure":     "2 Acres · Survey No. 45",
            "facing":        "North",
            "base_price":    4200000,
            "emd_amount":    420000,
            "auction_date":  "20 Jan 2027",
            "apply_by":      "18 Jan 2027",
            "status":        "Upcoming",
            "move_type":     "non_moveable",
            "asset_group":   "land",
        },
        {
            "notice_code":   "FC-BLR-D003",
            "bank_name":     "Demo Bank (Foreclosure Import)",
            "title":         "Industrial Land / Shed — Electronic City, Bengaluru",
            "locality":      "Bommasandra",
            "property_type": "industrial_land",
            "structure":     "5,000 Sq. Ft. · Industrial Shed",
            "facing":        "South",
            "base_price":    18000000,
            "emd_amount":    1800000,
            "auction_date":  "25 Jan 2027",
            "apply_by":      "23 Jan 2027",
            "status":        "Upcoming",
            "move_type":     "non_moveable",
            "asset_group":   "land",
        },
    ]


def _parse_html_listings(html: str) -> list:
    """
    Parse HTML from foreclosure portal into raw listing dicts.

    ══════════════════════════════════════════════════════════════
    HOW TO IMPLEMENT FOR YOUR SITE:
    ══════════════════════════════════════════════════════════════
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    results = []

    for card in soup.select(".property-card"):   # adjust selector for your site
        results.append({
            "notice_code":   card.select_one(".notice-ref")?.get_text(strip=True) or "",
            "bank_name":     card.select_one(".bank-name")?.get_text(strip=True) or "",
            "title":         card.select_one(".property-title")?.get_text(strip=True) or "",
            "locality":      card.select_one(".location")?.get_text(strip=True) or "",
            "base_price":    _parse_price(card.select_one(".reserve-price")?.get_text() or "0"),
            "emd_amount":    _parse_price(card.select_one(".emd-amount")?.get_text() or "0"),
            "auction_date":  card.select_one(".auction-date")?.get_text(strip=True) or "",
            "apply_by":      card.select_one(".apply-by")?.get_text(strip=True) or "",
            "status":        card.select_one(".status-badge")?.get_text(strip=True) or "Upcoming",
        })
    return results
    ══════════════════════════════════════════════════════════════
    """
    return []


def _parse_price(text: str) -> int:
    """Extract integer price from strings like '₹1,62,00,000' or 'Rs. 95 Lakhs'."""
    text = text.replace(",", "").replace("₹", "").replace("Rs.", "").strip()
    # Handle lakhs
    lakh_match = re.search(r"([\d.]+)\s*[Ll]akh", text)
    if lakh_match:
        return int(float(lakh_match.group(1)) * 100000)
    # Handle crores
    cr_match = re.search(r"([\d.]+)\s*[Cc]r", text)
    if cr_match:
        return int(float(cr_match.group(1)) * 10000000)
    # Plain number
    num = re.sub(r"[^\d]", "", text)
    return int(num) if num else 0


# ── Normalize raw → BidBengaluru schema ──────────────────────────────────────

def _normalize(raw: dict) -> Optional[dict]:
    """Map a raw scraped row to BidBengaluru's listings schema."""
    notice_code = (raw.get("notice_code") or "").strip()
    if not notice_code:
        # Generate a stable code from title+bank hash if not present
        h = hashlib.md5(f"{raw.get('title','')}{raw.get('bank_name','')}".encode()).hexdigest()[:8]
        notice_code = f"FC-AUTO-{h.upper()}"

    locality = (raw.get("locality") or raw.get("area") or "Bengaluru").strip()
    zone_key = _infer_zone_key(locality)

    # Map zone_key back to legacy zone field (NORTH/EAST/etc.) for backward compat
    zone_legacy_map = {
        "ZONE1_MG_ROAD":           "CENTRAL",
        "ZONE2_ELECTRONIC_CITY":   "SOUTH",
        "ZONE3_SARJAPUR":          "SOUTH",
        "ZONE4_WHITEFIELD":        "EAST",
        "ZONE5_DEVANAHALLI":       "NORTH",
    }
    zone = zone_legacy_map.get(zone_key, "CENTRAL")

    asset_group = raw.get("asset_group") or _infer_asset_group(raw.get("property_type", ""))
    item_kind   = raw.get("property_type") or _infer_item_kind(asset_group)
    move_type   = raw.get("move_type") or ("non_moveable" if asset_group in
                  ("residential", "commercial_land", "land") else "moveable")

    structure  = raw.get("structure") or ""
    facing     = raw.get("facing") or ""
    specs = f"{structure} · {facing} Facing".strip(" ·") if structure else facing

    base_price = int(raw.get("base_price") or 0)
    emd_amount = int(raw.get("emd_amount") or max(1, int(base_price * 0.1)))
    if base_price <= 0:
        return None

    return {
        "notice_code":       notice_code,
        "bank_name":         (raw.get("bank_name") or "Bank Auction").strip(),
        "authorized_officer": raw.get("authorized_officer") or "",
        "title":             (raw.get("title") or locality).strip(),
        "zone":              zone,
        "zone_key":          zone_key,
        "public_area":       locality,
        "exact_address":     raw.get("exact_address") or locality,
        "latitude":          raw.get("latitude"),
        "longitude":         raw.get("longitude"),
        "pincode":           raw.get("pincode") or "",
        "move_type":         move_type,
        "asset_group":       asset_group,
        "item_kind":         item_kind,
        "power_type":        raw.get("power_type") or "na",
        "fuel_type":         raw.get("fuel_type") or "na",
        "specs_summary":     specs or f"{asset_group.replace('_',' ').title()} · Bengaluru",
        "possession_type":   raw.get("possession_type") or "Physical",
        "encumbrance_notes": raw.get("encumbrance_notes") or "",
        "tax_dues_status":   raw.get("tax_dues_status") or "",
        "eauction_provider": raw.get("eauction_provider") or "Foreclosure Portal",
        "base_price":        base_price,
        "emd_amount":        emd_amount,
        "min_increment":     int(raw.get("min_increment") or max(5000, int(base_price * 0.005))),
        "apply_by":          raw.get("apply_by") or raw.get("auction_date") or "",
        "auction_date":      raw.get("auction_date") or "",
        "closing_at":        raw.get("closing_at"),
        "status":            raw.get("status") or "Upcoming",
        "img1":              raw.get("img1") or "",
        "img2":              raw.get("img2") or "",
        "video":             raw.get("video") or "",
        "synced_from":       "foreclosure_portal",
    }


def _infer_asset_group(property_type: str) -> str:
    pt = property_type.lower()
    if pt in ("agricultural_land", "industrial_land", "land_for_lease",
              "vacant_land", "layout_plot", "converted_land", "fields"):
        return "land"
    if pt in ("flat_apartment", "individual_house", "residential_plot",
              "farmhouse", "row_house"):
        return "residential"
    if pt in ("office_space", "retail_shop", "commercial_building",
              "industrial_plot", "warehouse"):
        return "commercial_land"
    if pt in ("scooty", "commuter_bike", "sport_cruiser", "electric_2w"):
        return "2_wheeler"
    if pt in ("hatchback", "sedan", "suv_muv", "luxury_car", "electric_car"):
        return "4_wheeler"
    if pt in ("lorry_truck", "bus", "delivery_van", "construction"):
        return "commercial_heavy"
    return "residential"


def _infer_item_kind(asset_group: str) -> str:
    defaults = {
        "residential":      "flat_apartment",
        "commercial_land":  "office_space",
        "land":             "agricultural_land",
        "2_wheeler":        "scooty",
        "4_wheeler":        "sedan",
        "commercial_heavy": "lorry_truck",
        "other_assets":     "plant_machinery",
    }
    return defaults.get(asset_group, "flat_apartment")


# ── DB upsert ─────────────────────────────────────────────────────────────────

def _upsert_listing(data: dict, dry_run: bool) -> str:
    """
    Insert new listing or update changed fields.
    Returns: 'new' | 'updated' | 'unchanged' | 'sold'
    """
    now = datetime.now(timezone.utc).isoformat()
    nc = data["notice_code"]

    with get_conn() as conn:
        existing = conn.execute(
            "SELECT * FROM listings WHERE notice_code = ?", (nc,)
        ).fetchone()

        # Check if status changed to Sold on the portal
        if data["status"] in ("Sold", "Closed", "Awarded"):
            if existing:
                if not dry_run:
                    conn.execute(
                        "UPDATE listings SET status='Sold', sold_at=? WHERE notice_code=?",
                        (now, nc),
                    )
                logger.info(f"Marked SOLD: {nc}")
                return "sold"

        if not existing:
            if not dry_run:
                conn.execute(
                    """
                    INSERT INTO listings (
                        notice_code, bank_name, authorized_officer, title,
                        zone, zone_key, public_area, exact_address, latitude, longitude, pincode,
                        move_type, asset_group, item_kind, power_type, fuel_type,
                        specs_summary, possession_type, encumbrance_notes, tax_dues_status,
                        eauction_provider, base_price, emd_amount, min_increment, highest_bid,
                        apply_by, auction_date, closing_at, status,
                        img1, img2, video, synced_from, created_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        data["notice_code"], data["bank_name"], data["authorized_officer"],
                        data["title"], data["zone"], data["zone_key"], data["public_area"],
                        data["exact_address"], data["latitude"], data["longitude"], data["pincode"],
                        data["move_type"], data["asset_group"], data["item_kind"],
                        data["power_type"], data["fuel_type"], data["specs_summary"],
                        data["possession_type"], data["encumbrance_notes"], data["tax_dues_status"],
                        data["eauction_provider"], data["base_price"], data["emd_amount"],
                        data["min_increment"], data["base_price"],
                        data["apply_by"], data["auction_date"], data["closing_at"], data["status"],
                        data["img1"], data["img2"], data["video"], data["synced_from"], now,
                    ),
                )
            logger.info(f"NEW listing: {nc} — {data['title']}")
            return "new"

        # Check for meaningful changes
        ex = dict(existing)
        changed = any([
            str(ex.get("base_price")) != str(data["base_price"]),
            ex.get("status") != data["status"],
            ex.get("auction_date") != data["auction_date"],
            ex.get("emd_amount") != data["emd_amount"],
        ])

        if changed:
            if not dry_run:
                conn.execute(
                    """
                    UPDATE listings
                    SET base_price=?, emd_amount=?, status=?, auction_date=?,
                        apply_by=?, closing_at=?, synced_from=?
                    WHERE notice_code=?
                    """,
                    (
                        data["base_price"], data["emd_amount"], data["status"],
                        data["auction_date"], data["apply_by"], data["closing_at"],
                        data["synced_from"], nc,
                    ),
                )
            logger.info(f"UPDATED: {nc} — price/status/date changed")
            return "updated"

        return "unchanged"


def _to_ticker(data: dict) -> dict:
    """Format a listing for the WebSocket ticker broadcast."""
    return {
        "notice_code": data["notice_code"],
        "title":       data["title"],
        "bank":        data["bank_name"],
        "area":        data["public_area"],
        "price":       data["base_price"],
        "auction_date":data["auction_date"],
        "status":      data["status"],
        "asset_group": data["asset_group"],
        "zone_key":    data["zone_key"],
    }


def _write_audit(summary: dict):
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO audit_logs (actor_mobile, action, entity_type, entity_id, details, ip_address, created_at)
            VALUES ('system', 'foreclosure_sync', 'sync', '', ?, '', ?)
            """,
            (json.dumps(summary), now),
        )


# ── CLI entrypoint ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="BidBengaluru Foreclosure Sync")
    parser.add_argument("--dry-run", action="store_true", help="Run without writing to DB")
    args = parser.parse_args()
    result = run_sync(dry_run=args.dry_run)
    print(json.dumps(result, indent=2))
