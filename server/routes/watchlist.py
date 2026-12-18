from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from server.db import get_conn
from server.schemas import SavedSearchRequest, WatchlistRequest
from server.security import require_user

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])


@router.get("")
def get_watchlist(user=Depends(require_user)):
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT w.id, w.listing_id, l.title, l.bank_name, l.base_price,
                   l.highest_bid, l.status, l.apply_by, l.auction_date,
                   l.public_area, l.zone, l.move_type, l.asset_group, l.img1
            FROM watchlist w
            JOIN listings l ON w.listing_id = l.id
            WHERE w.mobile = ?
            ORDER BY w.id DESC
            """,
            (user["mobile"],),
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/toggle")
def toggle_watchlist(payload: WatchlistRequest, user=Depends(require_user)):
    if user["mobile"] != payload.mobile and user.get("role") not in ("admin", "staff"):
        raise HTTPException(status_code=403, detail="Cannot modify watchlist for another user.")

    with get_conn() as conn:
        existing = conn.execute(
            "SELECT id FROM watchlist WHERE mobile = ? AND listing_id = ?",
            (payload.mobile, payload.listing_id),
        ).fetchone()

        if existing:
            conn.execute(
                "DELETE FROM watchlist WHERE mobile = ? AND listing_id = ?",
                (payload.mobile, payload.listing_id),
            )
            return {"status": "removed", "listing_id": payload.listing_id}
        else:
            conn.execute(
                "INSERT INTO watchlist (mobile, listing_id) VALUES (?, ?)",
                (payload.mobile, payload.listing_id),
            )
            return {"status": "saved", "listing_id": payload.listing_id}


@router.get("/saved-searches")
def get_saved_searches(user=Depends(require_user)):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM saved_searches WHERE mobile = ? ORDER BY id DESC",
            (user["mobile"],),
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/saved-searches")
def save_search(payload: SavedSearchRequest, user=Depends(require_user)):
    if user["mobile"] != payload.mobile and user.get("role") not in ("admin", "staff"):
        raise HTTPException(status_code=403, detail="Cannot save search for another user.")

    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO saved_searches (mobile, label, filter_json, created_at) VALUES (?, ?, ?, ?)",
            (payload.mobile, payload.label.strip(), payload.filter_json, now),
        )
    return {"status": "saved", "search_id": cur.lastrowid}


@router.delete("/saved-searches/{search_id}")
def delete_saved_search(search_id: int, user=Depends(require_user)):
    with get_conn() as conn:
        row = conn.execute("SELECT mobile FROM saved_searches WHERE id = ?", (search_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Saved search not found.")
        if row["mobile"] != user["mobile"] and user.get("role") not in ("admin", "staff"):
            raise HTTPException(status_code=403, detail="Not your saved search.")
        conn.execute("DELETE FROM saved_searches WHERE id = ?", (search_id,))
    return {"status": "deleted"}
