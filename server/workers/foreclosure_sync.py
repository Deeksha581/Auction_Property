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
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=30000)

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

            # Wait for redirect away from login page (up to 15s)
            try:
                page.wait_for_url(lambda url: "log-in" not in url and "login" not in url, timeout=15000)
            except PWTimeout:
                # Still on login page — try pressing Enter on password field
                try:
                    page.keyboard.press("Enter")
                    page.wait_for_load_state("domcontentloaded", timeout=10000)
                except Exception:
                    pass

            page.wait_for_load_state("domcontentloaded", timeout=15000)
            logger.info(f"After login URL: {page.url}")

            # Give JS time to render session
            page.wait_for_timeout(2000)

            # Check if login succeeded by looking for account/logout indicators
            logged_in = False
            for indicator in ["logout", "my-account", "dashboard", "my account", "sign out", "profile"]:
                if indicator in page.url.lower() or page.query_selector(f'a:has-text("{indicator}")'):
                    logged_in = True
                    break
            if not logged_in:
                logger.warning(
                    f"Login may not have succeeded. Current URL: {page.url}. "
                    "Check FORECLOSURE_EMAIL and FORECLOSURE_PASSWORD in .env"
                )
            else:
                logger.info("Login confirmed.")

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
    """Paginates through listing pages and extracts rows using Playwright DOM queries."""
    from playwright.sync_api import TimeoutError as PWTimeout
    all_rows = []

    for pg in range(1, MAX_PAGES + 1):
        url = f"{base_url}?page={pg}" if pg > 1 else base_url
        logger.info(f"Scraping {category} page {pg}: {url}")

        try:
            page.goto(url, wait_until="domcontentloaded", timeout=25000)
        except Exception as e:
            if "ERR_ABORTED" in str(e):
                try:
                    page.goto(url, wait_until="load", timeout=25000)
                except Exception:
                    logger.warning(f"ERR_ABORTED on page {pg} — stopping")
                    break
            else:
                logger.warning(f"Error on page {pg}: {e} — stopping")
                break

        # Wait for JS to render the listing cards
        # From screenshot: each card has a date box (Jan/18) + title + bank name + price
        page.wait_for_timeout(3000)

        # Extract listings directly via Playwright evaluate (runs in browser JS context)
        rows = _extract_via_js(page, category)

        if not rows:
            logger.info(f"No rows on {category} page {pg} — stopping")
            break

        all_rows.extend(rows)
        logger.info(f"  → {len(rows)} rows on page {pg} (total: {len(all_rows)})")

        # Check for next page
        try:
            has_next = page.query_selector('a[rel="next"], a:has-text("›"), nav a:last-child')
            if not has_next:
                logger.info(f"No next page — done at page {pg}")
                break
        except Exception:
            break

        time.sleep(1.5)

    return all_rows


def _extract_via_js(page, category: str) -> list:
    """
    Use Playwright's evaluate() to run JavaScript in the browser and extract
    listing data directly from the rendered DOM — bypasses BeautifulSoup
    since the page is JS-rendered.
    """
    try:
        listings = page.evaluate("""
            () => {
                const results = [];

                // Each listing card: look for containers that have a price (₹)
                // and a title link. ForeclosureIndia renders cards as <article>
                // or <li> or <div> elements.
                const containers = document.querySelectorAll(
                    'article, li.listing, div.listing-item, ' +
                    'div[class*="auction"], div[class*="listing"], ' +
                    'section.listings > div, main li, .property-list > *'
                );

                containers.forEach(card => {
                    const text = card.innerText || '';

                    // Must contain a price
                    if (!text.includes('₹') && !text.includes('Rs')) return;
                    // Must contain auction date info
                    if (!text.includes('Jan') && !text.includes('Feb') &&
                        !text.includes('Mar') && !text.includes('Apr') &&
                        !text.includes('May') && !text.includes('Jun') &&
                        !text.includes('Jul') && !text.includes('Aug') &&
                        !text.includes('Sep') && !text.includes('Oct') &&
                        !text.includes('Nov') && !text.includes('Dec')) return;

                    // Title: first heading or link — skip the date box text
                    // The date box is a separate element (month + day number)
                    // The title is the first meaningful text link
                    const titleEl = card.querySelector('h2, h3, h4, a[href*="listing"], a[href*="auction"], .title');
                    let title = titleEl ? titleEl.innerText.trim() : '';
                    // Clean up: remove leading "Jan\n18" date artefacts
                    title = title.replace(/^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\\s*\\d{0,2}\\s*/i, '').trim();
                    if (!title || title.length < 4) return;

                    // Bank name: second line of text, not title, not price, not date
                    const paras = card.querySelectorAll('p, span, div');
                    let bank = '';
                    for (const p of paras) {
                        const t = p.innerText.trim();
                        if (t.length > 4 && t !== title &&
                            !t.includes('₹') && !t.includes('Auction') &&
                            !t.includes('Apply') && !t.startsWith('ID') &&
                            !t.includes('Share') && !t.includes('EMD') &&
                            !t.includes('Reserve')) {
                            bank = t;
                            break;
                        }
                    }

                    // All prices on card
                    const priceMatches = [...text.matchAll(/₹\\s*([\\d,]+(?:\\.\\d+)?)/g)];
                    const prices = priceMatches
                        .map(m => parseInt(m[1].replace(/,/g, '')))
                        .filter(p => p > 0)
                        .sort((a, b) => b - a);
                    const basePrice = prices[0] || 0;
                    const emd = prices.length > 1 ? prices[prices.length - 1] : Math.round(basePrice * 0.1);

                    // Auction date: "Auction 18 Jan 2027"
                    const auctionMatch = text.match(/Auction\\s+(\\d{1,2}\\s+\\w+\\s+\\d{4})/i);
                    const auctionDate = auctionMatch ? auctionMatch[1] : '';

                    // Apply by date
                    const applyMatch = text.match(/Apply\\s+by\\s+(\\d{1,2}\\s+\\w+\\s+\\d{4})/i);
                    const applyBy = applyMatch ? applyMatch[1] : auctionDate;

                    // Listing ID
                    const idMatch = text.match(/ID\\s+(\\d{5,})/);
                    const listingId = idMatch ? idMatch[1] : '';

                    // Link
                    const linkEl = card.querySelector('a[href]');
                    const href = linkEl ? linkEl.href : '';

                    if (basePrice > 0) {
                        results.push({
                            title,
                            bank,
                            basePrice,
                            emd,
                            auctionDate,
                            applyBy,
                            listingId,
                            href,
                            fullText: text.substring(0, 300),
                        });
                    }
                });

                return results;
            }
        """)
    except Exception as e:
        logger.warning(f"JS evaluate failed: {e}")
        return []

    if not listings:
        return []

    logger.info(f"JS extracted {len(listings)} raw items from DOM")

    # Convert to our raw format
    results = []
    for item in listings:
        try:
            title      = item.get("title", "").split("\n")[0].strip()
            # Remove any leading month/date artifacts (e.g. "Jan\n18\n")
            title = re.sub(r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s*\n?\s*\d{1,2}\s*\n?\s*", "", title, flags=re.IGNORECASE).strip()
            if not title:
                continue
            base_price = int(item.get("basePrice", 0))
            emd        = int(item.get("emd", 0)) or int(base_price * 0.10)
            listing_id = item.get("listingId", "")
            full_text  = item.get("fullText", "")

            if not base_price:
                continue

            # Locality from title: "Plot in Ballari" → "Ballari"
            locality = "Bengaluru"
            m = re.search(r"\bin\s+([A-Za-z][a-zA-Z\s]+?)(?:\s*$|\s+\d|\s*,)", title)
            if m:
                locality = m.group(1).strip()

            prop_type, asset_grp, move_tp = _infer_types(title + " " + full_text)

            results.append({
                "notice_code":   f"FCI-{listing_id}" if listing_id else "",
                "bank_name":     bank,
                "title":         title,
                "locality":      locality,
                "property_type": prop_type,
                "asset_group":   asset_grp,
                "move_type":     move_tp,
                "base_price":    base_price,
                "emd_amount":    emd,
                "auction_date":  item.get("auctionDate", ""),
                "apply_by":      item.get("applyBy", ""),
                "status":        "Live Bidding",
                "detail_url":    item.get("href", ""),
                "source":        "foreclosureindia",
            })
        except Exception as e:
            logger.debug(f"Item convert error: {e}")
            continue

    return results


def _parse_html(html: str, category: str) -> list:
    """
    Parse ForeclosureIndia listing HTML.

    From screenshot, each listing card looks like:
    ┌────────────────────────────────────────────────────────────────┐
    │  [Jan]  │  Plot in Ballari                      ₹ 19,44,000   │
    │  [ 18]  │  Assets Care & Reconstruction...  Reserve price      │
    │         │  Auction 18 Jan 2027 | Apply by 17 Jan 2027  ₹EMD   │
    │         │  ID 2513164                                          │
    └────────────────────────────────────────────────────────────────┘
    """
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        logger.warning("beautifulsoup4 not installed — pip install beautifulsoup4")
        return []

    soup = BeautifulSoup(html, "html.parser")
    results = []

    # ── Strategy 1: article / section cards (JS-rendered card layout) ────────
    # Try every container that looks like a listing card
    card_selectors = [
        "article",
        "li.listing",
        "div.listing-item",
        "div.auction-card",
        "div.property-card",
        ".auction-listing",
        "div[class*='listing']",
        "div[class*='auction']",
    ]

    cards = []
    for sel in card_selectors:
        found = soup.select(sel)
        if found:
            cards = found
            logger.debug(f"Cards via '{sel}': {len(found)}")
            break

    for card in cards:
        try:
            text = card.get_text(" ", strip=True)

            # Must have price and either bank or auction date
            if "₹" not in text and "Rs" not in text:
                continue

            # Title: usually the largest/first heading in the card
            title_el = card.select_one("h2, h3, h4, strong, .title, a[href*='/listing']")
            title = title_el.get_text(strip=True) if title_el else ""

            # Bank name: second prominent text
            bank_els = card.select("p, span, div")
            bank = ""
            for el in bank_els:
                t = el.get_text(strip=True)
                if len(t) > 5 and t != title and "₹" not in t and "Auction" not in t and "Apply" not in t and "ID" not in t:
                    bank = t
                    break

            # Listing ID
            id_match = re.search(r"ID\s+(\d{5,})", text)
            listing_id = id_match.group(1) if id_match else ""

            # Auction date: "Auction 18 Jan 2027" or "Auction 18-01-2027"
            auction_match = re.search(
                r"Auction\s+(\d{1,2}[-\s]\w+[-\s]\d{4}|\d{1,2}/\d{1,2}/\d{4}|\d{1,2}-\d{1,2}-\d{4})",
                text, re.IGNORECASE
            )
            auction_date = auction_match.group(1).strip() if auction_match else ""

            # Apply by date
            apply_match = re.search(
                r"Apply\s+by\s+(\d{1,2}[-\s]\w+[-\s]\d{4}|\d{1,2}/\d{1,2}/\d{4}|\d{1,2}-\d{1,2}-\d{4})",
                text, re.IGNORECASE
            )
            apply_by = apply_match.group(1).strip() if apply_match else auction_date

            # Reserve price (₹ X,XX,XXX)
            price_matches = re.findall(r"₹\s*([\d,]+(?:\.\d+)?(?:\s*(?:lakh|crore|cr|l))?)", text, re.IGNORECASE)
            base_price = 0
            emd_amount = 0
            if price_matches:
                prices = [_parse_price("₹" + p) for p in price_matches]
                prices = [p for p in prices if p > 0]
                if prices:
                    base_price = max(prices)
                    # EMD is usually the smaller second price (10% of reserve)
                    if len(prices) >= 2:
                        emd_amount = min(prices)
                    else:
                        emd_amount = int(base_price * 0.10)

            if not base_price:
                continue

            # Locality from title: "Plot in Ballari" → "Ballari"
            locality = "Bengaluru"
            in_match = re.search(r"\bin\s+([A-Z][a-zA-Z\s]+?)(?:\s*$|\s*\d|\s*,)", title)
            if in_match:
                locality = in_match.group(1).strip()

            # Infer property type
            prop_type, asset_grp, move_tp = _infer_types(title + " " + text)

            # Build notice code from listing ID
            notice_code = f"FCI-{listing_id}" if listing_id else ""

            # Detail URL
            link = card.select_one("a[href*='/listing'], a[href*='/auction']")
            detail_url = ""
            if link:
                href = link.get("href", "")
                detail_url = href if href.startswith("http") else BASE_URL + href

            results.append({
                "notice_code":   notice_code,
                "bank_name":     bank or "Bank Auction",
                "title":         title or f"{prop_type.replace('_', ' ').title()} in {locality}",
                "locality":      locality,
                "property_type": prop_type,
                "asset_group":   asset_grp,
                "move_type":     move_tp,
                "base_price":    base_price,
                "emd_amount":    emd_amount,
                "auction_date":  _parse_date(auction_date),
                "apply_by":      _parse_date(apply_by),
                "status":        "Live Bidding",
                "detail_url":    detail_url,
                "source":        "foreclosureindia",
            })
        except Exception as e:
            logger.debug(f"Card parse error: {e}")
            continue

    if results:
        return results

    # ── Strategy 2: Table rows (fallback for older/simpler pages) ────────────
    for table in soup.select("table"):
        rows = table.select("tr")
        if len(rows) < 2:
            continue
        for row in rows[1:]:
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

                if city_text and "bengaluru" not in city_text.lower() and "bangalore" not in city_text.lower():
                    continue

                prop_type, asset_grp, move_tp = _infer_types(prop_details)
                base_price = _parse_price(reserve_txt)
                if not base_price:
                    continue

                results.append({
                    "notice_code":   f"FCI-{listing_id}",
                    "bank_name":     institution,
                    "title":         prop_details or f"{prop_type} — Bengaluru",
                    "locality":      city_text,
                    "property_type": prop_type,
                    "asset_group":   asset_grp,
                    "move_type":     move_tp,
                    "base_price":    base_price,
                    "emd_amount":    int(base_price * 0.10),
                    "auction_date":  _parse_date(auction_date),
                    "apply_by":      _parse_date(auction_date),
                    "status":        "Live Bidding",
                    "source":        "foreclosureindia",
                })
            except Exception as e:
                logger.debug(f"Table row error: {e}")
                continue

    return results


def _infer_types(text: str):
    """Infer property_type, asset_group, move_type from listing text."""
    t = text.lower()
    if any(x in t for x in ["flat", "apartment", "2bhk", "3bhk", "1bhk"]):
        return "flat_apartment", "residential", "non_moveable"
    if any(x in t for x in ["house", "bungalow", "villa", "residential property"]):
        return "individual_house", "residential", "non_moveable"
    if any(x in t for x in ["plot", "site", "residential plot"]):
        return "residential_plot", "residential", "non_moveable"
    if any(x in t for x in ["agricultural", "farm land", "field", "acre", "guntha"]):
        return "agricultural_land", "land", "non_moveable"
    if any(x in t for x in ["industrial land", "factory", "industrial shed"]):
        return "industrial_land", "land", "non_moveable"
    if any(x in t for x in ["lease", "leasehold"]):
        return "land_for_lease", "land", "non_moveable"
    if any(x in t for x in ["land and building", "land & building", "vacant land", "open land", "open plot"]):
        return "vacant_land", "land", "non_moveable"
    if any(x in t for x in ["godown", "warehouse", "shed", "industrial"]):
        return "industrial_plot", "commercial_land", "non_moveable"
    if any(x in t for x in ["office", "commercial property", "shop", "showroom", "retail"]):
        return "office_space", "commercial_land", "non_moveable"
    if any(x in t for x in ["scooter", "scooty", "bike", "two wheeler", "two-wheeler", "motorcycle"]):
        return "scooty", "2_wheeler", "moveable"
    if any(x in t for x in ["truck", "lorry", "bus", "tipper", "commercial vehicle"]):
        return "lorry_truck", "commercial_heavy", "moveable"
    if any(x in t for x in ["car", "vehicle", "suv", "sedan", "hatchback", "four wheeler"]):
        return "sedan", "4_wheeler", "moveable"
    # Default
    return "flat_apartment", "residential", "non_moveable"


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
