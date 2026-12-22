from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from server.db import get_conn
from server.security import has_permission, require_user, require_admin

router = APIRouter(prefix="/api/bids", tags=["bids"])

ANTI_SNIPE_MINUTES = 5   # Extend auction by this many minutes if bid arrives within window
ANTI_SNIPE_WINDOW  = 5   # Minutes before closing_at that triggers an extension


class BidCreateRequest(BaseModel):
    listing_id: int
    amount: int = Field(..., gt=0)
    max_proxy_amount: Optional[int] = None


class DisputeRequest(BaseModel):
    reason: str = ""


@router.get("/{listing_id}")
def get_bids(listing_id: int):
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, listing_id, bidder_mobile, amount, is_proxy,
                   dispute_flagged, created_at
            FROM bids
            WHERE listing_id = ?
            ORDER BY amount DESC, id DESC
            LIMIT 20
            """,
            (listing_id,),
        ).fetchall()

    masked = []
    for r in rows:
        item = dict(r)
        mob = item.get("bidder_mobile") or ""
        item["bidder"] = f"XXXXXX{mob[-4:]}" if len(mob) >= 4 else "Bidder"
        item.pop("bidder_mobile", None)
        masked.append(item)
    return masked


@router.post("")
def place_bid(payload: BidCreateRequest, request: Request, user=Depends(require_user)):
    if not has_permission(user, "live_bidding"):
        raise HTTPException(
            status_code=403,
            detail="Upgrade to Pro Auction Pass or Investor Annual to place live bids.",
        )
    
    # EMD (Earnest Money Deposit) verification
    with get_conn() as conn:
        emd_record = conn.execute(
            """SELECT * FROM emd_payments 
               WHERE listing_id = ? AND mobile = ? AND status = 'verified'""",
            (payload.listing_id, user["mobile"])
        ).fetchone()
        
        if not emd_record:
            raise HTTPException(
                status_code=402,
                detail="EMD (Earnest Money Deposit) payment required before bidding. Please pay EMD first."
            )

    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    ip = request.client.host if request.client else ""

    with get_conn() as conn:
        listing = conn.execute(
            "SELECT * FROM listings WHERE id = ?", (payload.listing_id,)
        ).fetchone()
        if not listing:
            raise HTTPException(status_code=404, detail="Listing not found.")

        # Reject bids on closed auctions
        if listing["status"] in ("Sold", "Unsold", "H1 Pending"):
            raise HTTPException(status_code=400, detail=f"Bidding is closed for this listing (status: {listing['status']}).")

        inc = int(listing["min_increment"] or 5000)
        current_highest = int(listing["highest_bid"] or listing["base_price"] or 0)
        min_allowed = current_highest + inc

        if payload.amount < min_allowed:
            raise HTTPException(
                status_code=400,
                detail=f"Bid must be at least ₹{min_allowed:,} (current highest ₹{current_highest:,} + increment ₹{inc:,}).",
            )

        # Insert the bid
        conn.execute(
            """
            INSERT INTO bids (listing_id, bidder_mobile, amount, is_proxy, ip_address, created_at)
            VALUES (?, ?, ?, 0, ?, ?)
            """,
            (payload.listing_id, user["mobile"], payload.amount, ip, now_iso),
        )
        new_highest = payload.amount

        # ── Proxy / Auto-bid ──────────────────────────────────────────────────
        if payload.max_proxy_amount and payload.max_proxy_amount >= new_highest:
            if not has_permission(user, "proxy_bidding"):
                raise HTTPException(
                    status_code=403,
                    detail="Proxy bidding requires Pro Auction Pass or Investor Annual.",
                )
            conn.execute(
                """
                INSERT INTO proxy_bids (listing_id, bidder_mobile, max_amount, active, created_at)
                VALUES (?, ?, ?, 1, ?)
                ON CONFLICT(listing_id, bidder_mobile)
                DO UPDATE SET max_amount = excluded.max_amount, active = 1
                """,
                (payload.listing_id, user["mobile"], payload.max_proxy_amount, now_iso),
            )

        # ── Execute competing proxy bids ──────────────────────────────────────
        # Find other active proxy bids that can outbid the current bid
        competing_proxies = conn.execute(
            """
            SELECT * FROM proxy_bids
            WHERE listing_id = ? AND bidder_mobile != ? AND active = 1
            ORDER BY max_amount DESC
            LIMIT 1
            """,
            (payload.listing_id, user["mobile"]),
        ).fetchone()

        if competing_proxies:
            proxy = dict(competing_proxies)
            proxy_counter = new_highest + inc
            if proxy_counter <= proxy["max_amount"]:
                # Proxy fires an automatic counter-bid
                conn.execute(
                    """
                    INSERT INTO bids (listing_id, bidder_mobile, amount, is_proxy, ip_address, created_at)
                    VALUES (?, ?, ?, 1, 'proxy-system', ?)
                    """,
                    (payload.listing_id, proxy["bidder_mobile"], proxy_counter, now_iso),
                )
                new_highest = proxy_counter
            else:
                # Proxy max is exhausted — deactivate it
                conn.execute(
                    "UPDATE proxy_bids SET active = 0 WHERE id = ?",
                    (proxy["id"],),
                )

        # ── Update listing highest bid ────────────────────────────────────────
        # ── Anti-sniping: extend closing_at if bid lands in final window ──────
        closing_at_raw = listing["closing_at"]
        new_closing_at = closing_at_raw

        if closing_at_raw:
            try:
                closing_dt = datetime.fromisoformat(closing_at_raw.replace("Z", "+00:00"))
                time_left = (closing_dt - now).total_seconds() / 60  # minutes
                if 0 < time_left <= ANTI_SNIPE_WINDOW:
                    extended = closing_dt + timedelta(minutes=ANTI_SNIPE_MINUTES)
                    new_closing_at = extended.isoformat()
            except (ValueError, TypeError):
                pass

        conn.execute(
            "UPDATE listings SET highest_bid = ?, closing_at = ?, status = 'Live Bidding' WHERE id = ?",
            (new_highest, new_closing_at, payload.listing_id),
        )

        # Audit log
        conn.execute(
            """
            INSERT INTO audit_logs (actor_mobile, action, entity_type, entity_id, details, ip_address, created_at)
            VALUES (?, 'bid_placed', 'listing', ?, ?, ?, ?)
            """,
            (user["mobile"], str(payload.listing_id),
             f"amount={new_highest} anti_snipe={'yes' if new_closing_at != closing_at_raw else 'no'}",
             ip, now_iso),
        )

    anti_sniped = new_closing_at != closing_at_raw
    return {
        "status": "accepted",
        "listing_id": payload.listing_id,
        "highest_bid": new_highest,
        "closing_at": new_closing_at,
        "anti_sniped": anti_sniped,
    }


@router.post("/{bid_id}/dispute")
def flag_dispute(bid_id: int, payload: DisputeRequest, user=Depends(require_user)):
    """Allow a bidder or admin to flag a bid as disputed."""
    with get_conn() as conn:
        bid = conn.execute("SELECT * FROM bids WHERE id = ?", (bid_id,)).fetchone()
        if not bid:
            raise HTTPException(status_code=404, detail="Bid not found.")
        # Only the bidder themselves or admin can flag
        if bid["bidder_mobile"] != user["mobile"] and user.get("role") not in ("admin", "staff"):
            raise HTTPException(status_code=403, detail="You can only dispute your own bids.")

        conn.execute(
            "UPDATE bids SET dispute_flagged = 1, dispute_reason = ? WHERE id = ?",
            (payload.reason, bid_id),
        )
        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            INSERT INTO audit_logs (actor_mobile, action, entity_type, entity_id, details, ip_address, created_at)
            VALUES (?, 'bid_disputed', 'bid', ?, ?, '', ?)
            """,
            (user["mobile"], str(bid_id), payload.reason or "No reason given", now),
        )
        # Notify admin
        conn.execute(
            """
            INSERT INTO notifications (mobile, ntype, title, body, created_at)
            VALUES ('admin', 'bid_dispute', 'Bid Disputed', ?, ?)
            """,
            (f"Bid #{bid_id} on listing #{bid['listing_id']} disputed by {user['mobile']}. Reason: {payload.reason}", now),
        )
    return {"status": "flagged", "bid_id": bid_id}


@router.get("/disputes/list")
def list_disputes(_admin=Depends(require_admin)):
    """Admin: list all disputed bids."""
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT b.*, l.title AS listing_title
            FROM bids b
            LEFT JOIN listings l ON b.listing_id = l.id
            WHERE b.dispute_flagged = 1
            ORDER BY b.id DESC
            """,
        ).fetchall()
    masked = []
    for r in rows:
        item = dict(r)
        mob = item.get("bidder_mobile") or ""
        item["bidder"] = f"XXXXXX{mob[-4:]}" if len(mob) >= 4 else "Bidder"
        item.pop("bidder_mobile", None)
        masked.append(item)
    return masked
