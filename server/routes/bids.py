from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from server.db import get_conn
from server.security import has_permission, require_user

router = APIRouter(prefix="/api/bids", tags=["bids"])


class BidCreateRequest(BaseModel):
    listing_id: int
    amount: int = Field(..., gt=0)
    max_proxy_amount: Optional[int] = None


@router.get("/{listing_id}")
def get_bids(listing_id: int):
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, listing_id, bidder_mobile, amount, is_proxy, dispute_flagged, created_at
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

    now = datetime.now(timezone.utc).isoformat()
    ip = request.client.host if request.client else ""

    with get_conn() as conn:
        listing = conn.execute("SELECT * FROM listings WHERE id = ?", (payload.listing_id,)).fetchone()
        if not listing:
            raise HTTPException(status_code=404, detail="Listing not found.")

        inc = int(listing["min_increment"] or 5000)
        current_highest = int(listing["highest_bid"] or listing["base_price"] or 0)
        min_allowed = current_highest + inc

        if payload.amount < min_allowed:
            raise HTTPException(
                status_code=400,
                detail=f"Bid must be at least ₹{min_allowed:,} (current highest + ₹{inc:,} increment).",
            )

        conn.execute(
            """
            INSERT INTO bids (listing_id, bidder_mobile, amount, is_proxy, ip_address, created_at)
            VALUES (?, ?, ?, 0, ?, ?)
            """,
            (payload.listing_id, user["mobile"], payload.amount, ip, now),
        )

        new_highest = payload.amount

        if payload.max_proxy_amount and payload.max_proxy_amount >= new_highest:
            if not has_permission(user, "proxy_bidding"):
                raise HTTPException(status_code=403, detail="Proxy bidding requires Pro Auction Pass or Investor Annual.")
            conn.execute(
                """
                INSERT INTO proxy_bids (listing_id, bidder_mobile, max_amount, active, created_at)
                VALUES (?, ?, ?, 1, ?)
                ON CONFLICT(listing_id, bidder_mobile)
                DO UPDATE SET max_amount = excluded.max_amount, active = 1
                """,
                (payload.listing_id, user["mobile"], payload.max_proxy_amount, now),
            )

        conn.execute(
            "UPDATE listings SET highest_bid = ? WHERE id = ?",
            (new_highest, payload.listing_id),
        )

    return {
        "status": "accepted",
        "listing_id": payload.listing_id,
        "highest_bid": new_highest,
    }