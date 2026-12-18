"""
ForeclosureIndia.com — Real Sync Worker for BidBengaluru
=========================================================
Logs into https://foreclosureindia.com, scrapes all Bengaluru bank
auction listings (properties, vehicles, land), upserts into our DB,
and broadcasts live updates over WebSocket.

SETUP (.env):
  FORECLOSURE_LOGIN_URL=https://foreclosureindia.com/login
  FORECLOSURE_EMAIL=your@email.com
  FORECLOSURE_PASSWORD=yourpassword
  FORECLOSURE_SYNC_INTERVAL_MINUTES=60

RUN MANUALLY:
  python -m server.workers.foreclosure_sync
  python -m server.workers.foreclosure_sync --dry-run

INSTALL PLAYWRIGHT (first time only):
  pip install playwright
  playwright install chromium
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

# ── URLs ──────────────────────────────────────────────────────────────────────
BASE_URL         = "https://foreclosureindia.com"
LOGIN_URL        = "https://foreclosureindia.com/login"
BENGALURU_URL    = "https://foreclosureindia.com/bank-auctions/bengaluru"
VEHICLE_URL      = "https://foreclosureindia.com/vehicle-auctions/bengaluru"
MAX_PAGES        = 15   # max listing pages to scrape per run


# ── Main sync entry ───────────────────────────────────────────────────────────

def run_sync(dry_run: bool = False, ws_broadcast_fn=None):
    """
    Main sync function. Called by the scheduled worker or admin trigger endpoint.
    ws_broadcast_fn: optional async callable(dict) for WebSocket broadcast.
    """
    email    = settings.FORECLOSURE_EMAIL
    password = settings.FORECLOSURE_PASSWORD

    if not settings.FORECLOSURE_LOGIN_URL:
        logger.warning("FORECLOSURE_LOGIN_URL not set — sync skipped. Add to .env.")
        return {"status": "skipped", "reason": "FORECLOSURE_LOGIN_URL not configured"}

    if not email or not password:
        logger.warning("FORECLOSURE_EMAIL / FORECLOSURE_PASSWORD not set — sync skipped.")
        return {"status": "skipped", "reason": "Credentials not configured"}

    logger.info(f"Starting ForeclosureIndia sync for Bengaluru (dry_run={dry_run})")
    start = time.time()

    try:
        raw_listings = _scrape_bengaluru(email, password)
        logger.info(f"Scraped {len(raw_listings)} raw listings from ForeclosureIndia")
    except Exception as e:
        logger.error(f"Scrape failed: {e}", exc_info=True)
        return {"status": "error", "reason": str(e)}

    new_count = updated_count = sold_count = 0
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
        "total_scraped": len(raw_listings),
        "elapsed_seconds": elapsed,
    }
    logger.info(f"Sync complete: {summary}")

    if not dry_run:
        _write_audit(summary)

    # Broadcast to WebSocket ticker
    if ticker_items and ws_broadcast_fn:
        try:
            import asyncio
            payload = {
                "type": "ticker_update",
                "new": new_count,
                "updated": updated_count,
                "items": [_to_ticker(t) for t in ticker_items[:10]],
            }
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    asyncio.run_coroutine_threadsafe(ws_broadcast_fn(payload), loop)
            except Exception:
                pass
        except Exception as e:
            logger.warning(f"WS broadcast failed: {e}")

    return summary


# ── Real Playwright Scraper ───────────────────────────────────────────────────

def _scrape_bengaluru(email: str, password: str) -> list:
    """
    Uses Playwright (headless Chromium) to:
      1. Login to foreclosureindia.com with email + password
      2. Navigate to Bengaluru property + vehicle auction pages
      3. Paginate and extract all listing rows
      4. Return list of raw listing dicts
    """
    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout
    except ImportError:
        logger.error(
            "Playwright not installed. Run:\n"
            "  pip install playwright\n"
            "  playwright install chromium"
        )
        raise RuntimeError("Playwright not installed — see logs for instructions")

    results = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 800},
        )
        page = ctx.new_page()

        try:
            # ── Step 1: Login ──────────────────────────────────────────────
            logger.info(f"Navigating to login: {LOGIN_URL}")
            page.goto(LOGIN_URL, wait_until="networkidle", timeout=30000)

            # Fill email field (try multiple selectors)
            for sel in ['input[type="email"]', 'input[name="email"]', '#email']:
                try:
                    page.fill(sel, email, timeout=4000)
                    break
                except PWTimeout:
                    continue

            # Fill password field
            for sel in ['input[type="password"]', 'input[name="password"]', '#password']:
                try:
                    page.fill(sel, password, timeout=4000)
                    break
                except PWTimeout:
                    continue

            # Submit login form
            for sel in ['button[type="submit"]', 'input[type="submit"]', 'button:has-text("Log in")', 'button:has-text("Login")', 'button:has-text("Sign in")']:
                try:
                    page.click(sel, timeout=4000)
                    break
                except PWTimeout:
                    continue

            page.wait_for_load_state("networkidle", timeout=15000)
            logger.info(f"Logged in. Current URL: {page.url}")

            # ── Step 2: Scrape property auctions ─────────────────────────
            results.extend(_scrape_pages(page, BENGALURU_URL, "property"))

            # ── Step 3: Scrape vehicle auctions ───────────────────────────
            results.extend(_scrape_pages(page, VEHICLE_URL, "vehicle"))

        except Exception as e:
            logger.error(f"Playwright scrape error: {e}", exc_info=True)
            raise
        finally:
            browser.close()

    return results


def _scrape_pages(page, base_url: str, category: str) -> list:
    """Paginates through listing pages and extracts rows."""
    from playwright.sync_api import TimeoutError as PWTimeout
    all_rows = []

    for pg in range(1, MAX_PAGES + 1):
        url = f"{base_url}?page={pg}" if pg > 1 else base_url
        logger.info(f"Scraping {category} page {pg}: {url}")

        try:
            page.goto(url, wait_until="networkidle", timeout=20000)
        except PWTimeout:
            logger.warning(f"Timeout loading page {pg} — stopping pagination")
            break

        # Wait for listing table or cards to appear
        try:
            page.wait_for_selector("table tr, .listing-card, .auction-row, [data-listing-id]", timeout=8000)
        except PWTimeout:
            logger.info(f"No listings found on page {pg} — end of results")
            break

        html = page.content()
        rows = _parse_html(html, category)

        if not rows:
            logger.info(f"No rows parsed on page {pg} — stopping")
            break

        all_rows.extend(rows)
        logger.info(f"  → {len(rows)} rows on page {pg} (total so far: {len(all_rows)})")

        # Check if there's a next page
        try:
            has_next = page.query_selector('a[rel="next"], a:has-text("Next"), .pagination-next')
            if not has_next:
                break
        except Exception:
            break

        time.sleep(1.5)  # be polite — rate limit

    return all_rows


def _parse_html(html: str, category: str) -> list:
    """
    Parse ForeclosureIndia listing HTML into raw dicts.
    The site uses a table: <table> with rows containing:
      Listing ID | Institution | Property details | City | Auction date | Reserve price | Link
    """
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        logger.warning("beautifulsoup4 not installed — pip install beautifulsoup4")
        return []

    soup = BeautifulSoup(html, "html.parser")
    results = []

    # ── Try table rows ────────────────────────────────────────────────────────
    for table in soup.select("table"):
        rows = table.select("tr")
        if len(rows) < 2:
            continue

        for row in rows[1:]:  # skip header
            cols = row.select("td")
            if len(cols) < 5:
                continue

            try:
                listing_id   = cols[0].get_text(strip=True)
                institution  = cols[1].get_text(strip=True)
                prop_details = cols[2].get_text(strip=True)
                city_text    = cols[3].get_text(strip=True) if len(cols) > 3 else "Bengaluru"
                auction_date = cols[4].get_text(strip=True) if len(cols) > 4 else ""
                reserve_txt  = cols[5].get_text(strip=True) if len(cols) > 5 else "0"

                # Skip non-Bengaluru rows
                if city_text and "bengaluru" not in city_text.lower() and "bangalore" not in city_text.lower():
                    continue

                # Extract listing link for detail URL
                link_tag = row.select_one("a[href]")
                detail_url = ""
                if link_tag:
                    href = link_tag.get("href", "")
                    detail_url = href if href.startswith("http") else BASE_URL + href

                # Infer property type from description
                desc_lower = prop_details.lower()
                if any(x in desc_lower for x in ["flat", "apartment"]):
                    prop_type, asset_group = "flat_apartment", "residential"
                elif any(x in desc_lower for x in ["house", "bungalow", "villa"]):
                    prop_type, asset_group = "individual_house", "residential"
                elif any(x in desc_lower for x in ["plot", "site", "residential plot"]):
                    prop_type, asset_group = "residential_plot", "residential"
                elif any(x in desc_lower for x in ["agricultural", "farm", "field", "acre"]):
                    prop_type, asset_group = "agricultural_land", "land"
                elif any(x in desc_lower for x in ["industrial", "factory", "shed", "godown", "warehouse"]):
                    prop_type, asset_group = "industrial_land", "land"
                elif any(x in desc_lower for x in ["lease", "leasehold"]):
                    prop_type, asset_group = "land_for_lease", "land"
                elif any(x in desc_lower for x in ["land and building", "land & building", "vacant land", "open land"]):
                    prop_type, asset_group = "vacant_land", "land"
                elif any(x in desc_lower for x in ["commercial", "office", "shop", "showroom", "retail"]):
                    prop_type, asset_group = "office_space", "commercial_land"
                elif any(x in desc_lower for x in ["car", "vehicle", "suv", "bike", "two-wheel", "truck", "lorry"]):
                    if any(x in desc_lower for x in ["bike", "scooter", "two-wheel"]):
                        prop_type, asset_group = "scooty", "2_wheeler"
                    elif any(x in desc_lower for x in ["truck", "lorry", "bus", "commercial"]):
                        prop_type, asset_group = "lorry_truck", "commercial_heavy"
                    else:
                        prop_type, asset_group = "sedan", "4_wheeler"
                else:
                    prop_type, asset_group = "flat_apartment", "residential"

                # Determine move_type
                move_type = "moveable" if asset_group in ("2_wheeler", "4_wheeler", "commercial_heavy") else "non_moveable"

                # Parse auction date — format from site: "DD-MM-YYYY"
                parsed_date = _parse_date(auction_date)

                results.append({
                    "notice_code":   f"FCI-{listing_id}" if listing_id else "",
                    "bank_name":     institution,
                    "title":         prop_details or f"{prop_type.replace('_', ' ').title()} — Bengaluru",
                    "locality":      city_text,
                    "property_type": prop_type,
                    "asset_group":   asset_group,
                    "move_type":     move_type,
                    "base_price":    _parse_price(reserve_txt),
                    "emd_amount":    0,  # not shown in table — set to 10% below
                    "auction_date":  parsed_date,
                    "apply_by":      parsed_date,
                    "status":        "Live Bidding",
                    "detail_url":    detail_url,
                    "source":        "foreclosureindia",
                })
            except Exception as e:
                logger.debug(f"Row parse error: {e}")
                continue

    # ── Try card-based layout ─────────────────────────────────────────────────
    for card in soup.select(".listing-card, .auction-card, [data-listing-id], .property-card"):
        try:
            listing_id  = card.get("data-listing-id") or card.select_one("[data-id]")
            institution = card.select_one(".bank, .institution, .lender")
            title_el    = card.select_one(".title, .property-title, h2, h3")
            price_el    = card.select_one(".price, .reserve-price, .amount")
            date_el     = card.select_one(".date, .auction-date")
            city_el     = card.select_one(".city, .location")

            if not title_el:
                continue

            city_text = city_el.get_text(strip=True) if city_el else "Bengaluru"
            if city_text and "bengaluru" not in city_text.lower() and "bangalore" not in city_text.lower():
                continue

            results.append({
                "notice_code":   f"FCI-CARD-{listing_id}" if listing_id else "",
                "bank_name":     institution.get_text(strip=True) if institution else "Bank Auction",
                "title":         title_el.get_text(strip=True),
                "locality":      city_text,
                "property_type": "flat_apartment",
                "asset_group":   "residential",
                "move_type":     "non_moveable",
                "base_price":    _parse_price(price_el.get_text() if price_el else "0"),
                "emd_amount":    0,
                "auction_date":  _parse_date(date_el.get_text() if date_el else ""),
                "apply_by":      "",
                "status":        "Live Bidding",
                "source":        "foreclosureindia",
            })
        except Exception:
            continue

    return results


# ── Price & Date Parsers ──────────────────────────────────────────────────────

def _parse_price(text: str) -> int:
    """Convert Indian price strings to integer rupees."""
    if not text:
        return 0
    text = str(text).replace(",", "").replace("₹", "").replace("Rs.", "").replace("Rs", "").strip()
    # Crore
    cr = re.search(r"([\d.]+)\s*[Cc]r(?:ore)?", text)
    if cr:
        return int(float(cr.group(1)) * 10_000_000)
    # Lakh
    lk = re.search(r"([\d.]+)\s*[Ll]akh?", text)
    if lk:
        return int(float(lk.group(1)) * 100_000)
    # Plain number
    num = re.sub(r"[^\d]", "", text)
    return int(num) if num else 0


def _parse_date(text: str) -> str:
    """Convert DD-MM-YYYY or DD/MM/YYYY to 'DD Mon YYYY' format for BidBengaluru."""
    if not text:
        return ""
    text = text.strip()
    # Try DD-MM-YYYY
    m = re.match(r"(\d{1,2})[-/](\d{1,2})[-/](\d{4})", text)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
        if 1 <= mo <= 12:
            return f"{d:02d} {months[mo-1]} {y}"
    # Already readable
    return text


# ── Normalize raw → BidBengaluru schema ──────────────────────────────────────

def _normalize(raw: dict) -> Optional[dict]:
    notice_code = (raw.get("notice_code") or "").strip()
    if not notice_code or notice_code == "FCI-":
        h = hashlib.md5(f"{raw.get('title','')}{raw.get('bank_name','')}".encode()).hexdigest()[:8]
        notice_code = f"FCI-{h.upper()}"

    locality = (raw.get("locality") or "Bengaluru").strip()
    zone_key  = _infer_zone_key(locality) or "ZONE1_MG_ROAD"

    zone_legacy_map = {
        "ZONE1_MG_ROAD":           "CENTRAL",
        "ZONE2_ELECTRONIC_CITY":   "SOUTH",
        "ZONE3_SARJAPUR":          "SOUTH",
        "ZONE4_WHITEFIELD":        "EAST",
        "ZONE5_DEVANAHALLI":       "NORTH",
    }
    zone = zone_legacy_map.get(zone_key, "CENTRAL")

    base_price = int(raw.get("base_price") or 0)
    if base_price <= 0:
        return None

    emd = int(raw.get("emd_amount") or max(1000, int(base_price * 0.10)))
    asset_group  = raw.get("asset_group") or "residential"
    item_kind    = raw.get("property_type") or "flat_apartment"
    move_type    = raw.get("move_type") or "non_moveable"

    auction_date = raw.get("auction_date") or ""
    apply_by     = raw.get("apply_by") or auction_date
    title        = (raw.get("title") or locality).strip()

    # Build a readable spec summary
    asset_labels = {
        "flat_apartment": "Flat / Apartment", "individual_house": "Individual House",
        "residential_plot": "Residential Plot", "agricultural_land": "Agricultural Land",
        "industrial_land": "Industrial Land", "land_for_lease": "Land for Lease",
        "vacant_land": "Vacant Land / Fields", "office_space": "Office Space",
        "retail_shop": "Retail Shop", "scooty": "Scooter / Scooty",
        "sedan": "Car / Sedan", "suv_muv": "SUV / MUV", "lorry_truck": "Truck / Lorry",
    }
    specs = f"{asset_labels.get(item_kind, item_kind.replace('_', ' ').title())} · Bengaluru · Bank Auction"

    return {
        "notice_code":       notice_code,
        "bank_name":         (raw.get("bank_name") or "Bank Auction").strip(),
        "authorized_officer":"",
        "title":             title,
        "zone":              zone,
        "zone_key":          zone_key,
        "public_area":       locality,
        "exact_address":     locality + ", Bengaluru",
        "latitude":          None,
        "longitude":         None,
        "pincode":           "",
        "move_type":         move_type,
        "asset_group":       asset_group,
        "item_kind":         item_kind,
        "power_type":        "na",
        "fuel_type":         "na",
        "specs_summary":     specs,
        "possession_type":   "Physical",
        "encumbrance_notes": "SARFAESI auction — verify encumbrance before bidding",
        "tax_dues_status":   "Verify BBMP / utility dues independently",
        "eauction_provider": "ForeclosureIndia",
        "base_price":        base_price,
        "emd_amount":        emd,
        "min_increment":     max(5000, int(base_price * 0.005)),
        "apply_by":          apply_by,
        "auction_date":      auction_date,
        "closing_at":        None,
        "status":            raw.get("status") or "Live Bidding",
        "img1":              "",
        "img2":              "",
        "video":             "",
        "synced_from":       "foreclosureindia.com",
    }


# ── DB Upsert ─────────────────────────────────────────────────────────────────

def _upsert_listing(data: dict, dry_run: bool) -> str:
    now = datetime.now(timezone.utc).isoformat()
    nc = data["notice_code"]

    with get_conn() as conn:
        existing = conn.execute(
            "SELECT * FROM listings WHERE notice_code = ?", (nc,)
        ).fetchone()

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
                        zone, zone_key, public_area, exact_address,
                        latitude, longitude, pincode,
                        move_type, asset_group, item_kind, power_type, fuel_type,
                        specs_summary, possession_type, encumbrance_notes,
                        tax_dues_status, eauction_provider,
                        base_price, emd_amount, min_increment, highest_bid,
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
                        data["eauction_provider"],
                        data["base_price"], data["emd_amount"], data["min_increment"], data["base_price"],
                        data["apply_by"], data["auction_date"], data["closing_at"], data["status"],
                        data["img1"], data["img2"], data["video"], data["synced_from"], now,
                    ),
                )
            logger.info(f"NEW: {nc} — {data['title'][:60]}")
            return "new"

        ex = dict(existing)
        changed = any([
            str(ex.get("base_price")) != str(data["base_price"]),
            ex.get("status") != data["status"],
            ex.get("auction_date") != data["auction_date"],
        ])

        if changed:
            if not dry_run:
                conn.execute(
                    """
                    UPDATE listings
                    SET base_price=?, status=?, auction_date=?,
                        apply_by=?, synced_from=?
                    WHERE notice_code=?
                    """,
                    (data["base_price"], data["status"], data["auction_date"],
                     data["apply_by"], data["synced_from"], nc),
                )
            logger.info(f"UPDATED: {nc}")
            return "updated"

        return "unchanged"


def _to_ticker(data: dict) -> dict:
    return {
        "notice_code":  data["notice_code"],
        "title":        data["title"],
        "bank":         data["bank_name"],
        "area":         data["public_area"],
        "price":        data["base_price"],
        "auction_date": data["auction_date"],
        "status":       data["status"],
        "asset_group":  data["asset_group"],
        "zone_key":     data["zone_key"],
    }


def _write_audit(summary: dict):
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO audit_logs
                (actor_mobile, action, entity_type, entity_id, details, ip_address, created_at)
            VALUES ('system', 'foreclosure_sync', 'sync', '', ?, '', ?)
            """,
            (json.dumps(summary), now),
        )


# ── CLI entrypoint ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="BidBengaluru — ForeclosureIndia Sync")
    parser.add_argument("--dry-run", action="store_true", help="Run without writing to DB")
    args = parser.parse_args()
    result = run_sync(dry_run=args.dry_run)
    print(json.dumps(result, indent=2))
