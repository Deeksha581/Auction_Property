from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from server.config import settings
from server.db import get_conn
from server.schemas import ListingCreateRequest
from server.security import get_optional_user, has_permission, require_admin

router = APIRouter(prefix="/api/listings", tags=["listings"])


def _sanitize_listing(row: dict, can_see_exact_location: bool) -> dict:
    item = dict(row)
    if not can_see_exact_location:
        item["exact_address"] = None
        item["latitude"] = None
        item["longitude"] = None
        item["location_locked"] = True
        item["location_hint"] = f"{item.get('public_area', '')}, Bengaluru".strip(", ")
    else:
        item["location_locked"] = False
        item["location_hint"] = item.get("exact_address") or item.get("public_area")
    return item


@router.get("")
def list_listings(
    zone: Optional[str] = Query(default=None),
    zone_key: Optional[str] = Query(default=None),
    public_area: Optional[str] = Query(default=None),
    move_type: Optional[str] = Query(default=None),
    asset_group: Optional[str] = Query(default=None),
    item_kind: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    user=Depends(get_optional_user),
):
    can_see_exact = has_permission(user, "exact_location")
    clauses, params = [], []

    # Exclude sold listings by default (auto-remove from live view)
    clauses.append("(status != 'Sold' OR status IS NULL)")

    if zone and zone.lower() != "all":
        clauses.append("UPPER(zone) = UPPER(?)")
        params.append(zone)
    if zone_key and zone_key.lower() != "all":
        # Strictly match zone_key — listings with empty zone_key are excluded
        clauses.append("zone_key = ?")
        params.append(zone_key)
    if public_area and public_area.lower() != "all":
        clauses.append("LOWER(public_area) LIKE ?")
        params.append(f"%{public_area.lower()}%")
    if move_type and move_type.lower() != "all":
        clauses.append("move_type = ?")
        params.append(move_type)
    if asset_group and asset_group.lower() != "all":
        clauses.append("asset_group = ?")
        params.append(asset_group)
    if item_kind and item_kind.lower() != "all":
        clauses.append("item_kind = ?")
        params.append(item_kind)
    if status and status.lower() != "all":
        clauses.append("status = ?")
        params.append(status)

    sql = "SELECT * FROM listings"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY id DESC"

    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_sanitize_listing(dict(r), can_see_exact) for r in rows]


@router.get("/ticker")
def get_ticker():
    """Public endpoint — returns recent live listings for the yellow marquee ticker."""
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, title, bank_name, public_area, zone, zone_key,
                   base_price, highest_bid, status, auction_date, apply_by,
                   asset_group, item_kind, move_type, closing_at
            FROM listings
            WHERE status NOT IN ('Sold', 'Unsold')
            ORDER BY id DESC
            LIMIT 30
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/{listing_id}")
def get_listing(listing_id: int, user=Depends(get_optional_user)):
    can_see_exact = has_permission(user, "exact_location")
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM listings WHERE id = ?", (listing_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Listing not found.")
    return _sanitize_listing(dict(row), can_see_exact)


@router.post("")
def create_listing(payload: ListingCreateRequest, _admin=Depends(require_admin)):
    now = datetime.now(timezone.utc).isoformat()
    # Use submitted zone_key or infer from public_area
    zone_key = payload.zone_key.strip() if payload.zone_key else _infer_zone_key(payload.public_area or "")

    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO listings (
                notice_code, bank_name, authorized_officer, title,
                zone, zone_key, public_area, exact_address, latitude, longitude, pincode,
                move_type, asset_group, item_kind, power_type, fuel_type,
                specs_summary, possession_type, encumbrance_notes, tax_dues_status, eauction_provider,
                base_price, emd_amount, min_increment, highest_bid,
                apply_by, auction_date, closing_at, status,
                img1, img2, video, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.notice_code.strip(),
                payload.bank_name.strip(),
                payload.authorized_officer.strip(),
                payload.title.strip(),
                payload.zone.strip().upper(),
                zone_key,
                payload.public_area.strip(),
                payload.exact_address.strip(),
                payload.latitude,
                payload.longitude,
                payload.pincode.strip(),
                payload.move_type.strip(),
                payload.asset_group.strip(),
                payload.item_kind.strip(),
                payload.power_type.strip(),
                payload.fuel_type.strip(),
                payload.specs_summary.strip(),
                payload.possession_type.strip(),
                payload.encumbrance_notes.strip(),
                payload.tax_dues_status.strip(),
                payload.eauction_provider.strip(),
                payload.base_price,
                payload.emd_amount,
                payload.min_increment,
                payload.base_price,
                payload.apply_by.strip(),
                payload.auction_date.strip(),
                payload.closing_at,
                payload.status.strip(),
                payload.img1.strip(),
                payload.img2.strip(),
                payload.video.strip(),
                now,
            ),
        )
        new_id = cur.lastrowid
    return {"id": new_id, "status": "created"}


@router.patch("/{listing_id}/mark-sold")
def mark_sold(listing_id: int, _admin=Depends(require_admin)):
    """Mark a listing as Sold — immediately removes it from public listing view."""
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        row = conn.execute("SELECT id FROM listings WHERE id = ?", (listing_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Listing not found.")
        conn.execute(
            "UPDATE listings SET status = 'Sold', sold_at = ? WHERE id = ?",
            (now, listing_id),
        )
    return {"status": "sold", "listing_id": listing_id, "sold_at": now}


# ── Zone metadata endpoint ────────────────────────────────────────────────────

zones_router = APIRouter(prefix="/api/zones", tags=["zones"])


@zones_router.get("")
def get_zones():
    """Returns all 5 Bengaluru zones with colors and localities."""
    return [
        {
            "key": k,
            "label": v["label"],
            "short": v["short"],
            "color": v["color"],
            "color_dark": v["color_dark"],
            "localities": v["localities"],
        }
        for k, v in settings.ZONES.items()
    ]


@zones_router.get("/taxonomy")
def get_taxonomy():
    """Returns full asset taxonomy: asset groups, item kinds, move types."""
    return {
        group_key: {
            "label": group["label"],
            "move_type": group["move_type"],
            "kinds": group["kinds"],
        }
        for group_key, group in settings.ASSET_TAXONOMY.items()
    }


# ── Helper: infer zone_key from locality name ─────────────────────────────────

def _infer_zone_key(area: str) -> str:
    """Match a locality string to one of the 5 zone keys."""
    area_lower = area.lower()
    for zone_key, zone_data in settings.ZONES.items():
        for locality in zone_data["localities"]:
            if locality.lower() in area_lower or area_lower in locality.lower():
                return zone_key
    return ""
