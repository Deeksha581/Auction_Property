from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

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
        item["location_hint"] = f"{item.get('public_area', '')}, Bengaluru {item.get('zone', '')}".strip(", ")
    else:
        item["location_locked"] = False
        item["location_hint"] = item.get("exact_address") or item.get("public_area")
    return item


@router.get("")
def list_listings(
    zone: Optional[str] = Query(default=None),
    public_area: Optional[str] = Query(default=None),
    move_type: Optional[str] = Query(default=None),
    asset_group: Optional[str] = Query(default=None),
    item_kind: Optional[str] = Query(default=None),
    user=Depends(get_optional_user),
):
    can_see_exact = has_permission(user, "exact_location")
    clauses = []
    params = []

    if zone and zone.lower() != "all":
        clauses.append("UPPER(zone) = UPPER(?)")
        params.append(zone)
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

    sql = "SELECT * FROM listings"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY id DESC"

    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_sanitize_listing(dict(r), can_see_exact) for r in rows]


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
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO listings (
                notice_code, bank_name, authorized_officer, title,
                zone, public_area, exact_address, latitude, longitude, pincode,
                move_type, asset_group, item_kind, power_type, fuel_type,
                specs_summary, possession_type, encumbrance_notes, tax_dues_status, eauction_provider,
                base_price, emd_amount, min_increment, highest_bid,
                apply_by, auction_date, closing_at, status,
                img1, img2, video, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.notice_code.strip(),
                payload.bank_name.strip(),
                payload.authorized_officer.strip(),
                payload.title.strip(),
                payload.zone.strip().upper(),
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