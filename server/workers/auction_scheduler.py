"""
Auction Scheduler
=================
Runs in a background daemon thread (started on FastAPI startup).

Does two things every minute:
  1. AUTO-EXPIRE: Listings whose closing_at has passed and are still
     "Live Bidding" or "Upcoming" get marked "Unsold" automatically.

  2. REMINDER: Listings whose auction_date is within the next 24 hours
     and reminder_sent=0 get a notification pushed to all watchlisted users.
"""
import logging
import time
from datetime import datetime, timedelta, timezone

from server.db import get_conn

logger = logging.getLogger("auction_scheduler")


def run_scheduler(ws_broadcast_fn=None):
    """Entry point. Call from a daemon thread on startup."""
    logger.info("Auction scheduler started.")
    while True:
        try:
            _auto_expire(ws_broadcast_fn)
            _send_reminders()
        except Exception as e:
            logger.error(f"Scheduler error: {e}")
        time.sleep(60)  # run every 60 seconds


# ── 1. Auto-expire past auctions ─────────────────────────────────────────────

def _auto_expire(ws_broadcast_fn=None):
    """
    Mark listings as 'Unsold' when their closing_at time has passed
    and no highest bid exceeds the base price (no winner).
    Mark as 'Sold' (H1 Pending → Sold) if there is a highest bid.
    """
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    with get_conn() as conn:
        # Find listings with a past closing_at that are still active
        rows = conn.execute(
            """
            SELECT id, title, closing_at, base_price, highest_bid, status
            FROM listings
            WHERE closing_at IS NOT NULL
              AND closing_at < ?
              AND status IN ('Live Bidding', 'Upcoming', 'EMD Deadline Soon')
            """,
            (now_iso,),
        ).fetchall()

        for row in rows:
            listing = dict(row)
            has_bid = listing["highest_bid"] > listing["base_price"]
            new_status = "H1 Pending" if has_bid else "Unsold"
            sold_at = now_iso if has_bid else None

            conn.execute(
                "UPDATE listings SET status = ?, sold_at = ? WHERE id = ?",
                (new_status, sold_at, listing["id"]),
            )
            conn.execute(
                """
                INSERT INTO audit_logs
                    (actor_mobile, action, entity_type, entity_id, details, ip_address, created_at)
                VALUES ('system', 'auction_expired', 'listing', ?, ?, '', ?)
                """,
                (str(listing["id"]), f"status→{new_status} closing_at={listing['closing_at']}", now_iso),
            )
            logger.info(f"Listing #{listing['id']} '{listing['title']}' → {new_status}")

            # Broadcast WebSocket update
            if ws_broadcast_fn and rows:
                try:
                    import asyncio
                    payload = {
                        "type": "listing_expired",
                        "listing_id": listing["id"],
                        "new_status": new_status,
                    }
                    try:
                        loop = asyncio.get_event_loop()
                        if loop.is_running():
                            asyncio.run_coroutine_threadsafe(ws_broadcast_fn(payload), loop)
                    except Exception:
                        pass
                except Exception as e:
                    logger.warning(f"WS broadcast failed: {e}")


# ── 2. Auction date reminders ─────────────────────────────────────────────────

def _send_reminders():
    """
    For every listing whose auction_date is within the next 24 hours
    and reminder_sent = 0, push a notification to all users who have
    that listing in their watchlist.
    """
    now = datetime.now(timezone.utc)
    # We use auction_date (text) so parse defensively
    cutoff = (now + timedelta(hours=24)).strftime("%d %b %Y")  # e.g. "02 Jan 2027"
    now_str = now.strftime("%d %b %Y")
    now_iso = now.isoformat()

    with get_conn() as conn:
        # Get listings where auction_date text matches today or tomorrow and reminder not sent
        rows = conn.execute(
            """
            SELECT id, title, bank_name, auction_date, base_price
            FROM listings
            WHERE reminder_sent = 0
              AND status IN ('Live Bidding', 'Upcoming', 'EMD Deadline Soon')
            """,
        ).fetchall()

        for row in rows:
            listing = dict(row)
            auction_date_str = listing.get("auction_date", "")

            # Try to parse the auction date
            due_soon = False
            for fmt in ("%d %b %Y", "%d %B %Y", "%Y-%m-%d"):
                try:
                    auction_dt = datetime.strptime(auction_date_str, fmt)
                    auction_dt = auction_dt.replace(tzinfo=timezone.utc)
                    hours_left = (auction_dt - now).total_seconds() / 3600
                    if 0 < hours_left <= 24:
                        due_soon = True
                    break
                except (ValueError, TypeError):
                    continue

            if not due_soon:
                continue

            # Find all watchlisted users for this listing
            watchers = conn.execute(
                "SELECT mobile FROM watchlist WHERE listing_id = ?",
                (listing["id"],),
            ).fetchall()

            fmt_price = f"₹{listing['base_price']:,}"
            msg = (
                f"⏰ Auction tomorrow: {listing['title']} · "
                f"Reserve {fmt_price} · {listing['bank_name']} · "
                f"Auction date: {auction_date_str}"
            )

            for w in watchers:
                conn.execute(
                    """
                    INSERT INTO notifications
                        (mobile, ntype, title, body, created_at)
                    VALUES (?, 'auction_reminder', '⏰ Auction Tomorrow', ?, ?)
                    """,
                    (w["mobile"], msg, now_iso),
                )

            # Mark reminder sent
            conn.execute(
                "UPDATE listings SET reminder_sent = 1 WHERE id = ?",
                (listing["id"],),
            )
            logger.info(
                f"Reminder sent for listing #{listing['id']} '{listing['title']}' "
                f"to {len(watchers)} watcher(s)"
            )
