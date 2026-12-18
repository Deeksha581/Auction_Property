from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from server.db import get_conn
from server.schemas import EnquiryRequest, EnquiryUpdateRequest, VisitRequest
from server.security import require_admin

router = APIRouter(prefix="/api/enquiries", tags=["enquiries"])


@router.post("")
def submit_enquiry(payload: EnquiryRequest):
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO enquiries
                (listing_id, buyer_name, buyer_phone, buyer_email, lead_source,
                 needs_loan, partner_code, note, follow_up_status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'New', ?)
            """,
            (
                payload.listing_id,
                payload.buyer_name.strip(),
                payload.buyer_phone.strip(),
                payload.buyer_email.strip(),
                payload.lead_source.strip(),
                payload.needs_loan,
                payload.partner_code.strip(),
                payload.note.strip(),
                now,
            ),
        )
    return {"status": "submitted", "enquiry_id": cur.lastrowid}


@router.get("")
def list_enquiries(
    status: Optional[str] = Query(default=None),
    listing_id: Optional[int] = Query(default=None),
    _admin=Depends(require_admin),
):
    clauses, params = [], []
    if status and status.lower() != "all":
        clauses.append("follow_up_status = ?")
        params.append(status)
    if listing_id:
        clauses.append("listing_id = ?")
        params.append(listing_id)

    sql = "SELECT e.*, l.title AS listing_title FROM enquiries e LEFT JOIN listings l ON e.listing_id = l.id"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY e.id DESC"

    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


@router.patch("/{enquiry_id}")
def update_enquiry(enquiry_id: int, payload: EnquiryUpdateRequest, _admin=Depends(require_admin)):
    updates = {}
    if payload.assigned_to is not None:
        updates["assigned_to"] = payload.assigned_to
    if payload.follow_up_status is not None:
        updates["follow_up_status"] = payload.follow_up_status
    if payload.next_follow_up is not None:
        updates["next_follow_up"] = payload.next_follow_up
    if payload.note is not None:
        updates["note"] = payload.note

    if not updates:
        raise HTTPException(status_code=400, detail="Nothing to update.")

    set_clause = ", ".join(f"{k} = ?" for k in updates)
    with get_conn() as conn:
        conn.execute(f"UPDATE enquiries SET {set_clause} WHERE id = ?", list(updates.values()) + [enquiry_id])
    return {"status": "updated", "enquiry_id": enquiry_id}


# ── Visit / Inspection Booking ────────────────────────────────────────────────

@router.post("/visits")
def book_visit(payload: VisitRequest):
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO visits (listing_id, mobile, preferred_date, status, created_at)
            VALUES (?, ?, ?, 'Requested', ?)
            """,
            (payload.listing_id, payload.mobile, payload.preferred_date, now),
        )
    return {"status": "requested", "visit_id": cur.lastrowid}


@router.get("/visits")
def list_visits(_admin=Depends(require_admin)):
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT v.*, l.title AS listing_title
            FROM visits v LEFT JOIN listings l ON v.listing_id = l.id
            ORDER BY v.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.patch("/visits/{visit_id}")
def update_visit(visit_id: int, status: str, field_notes: str = "", _admin=Depends(require_admin)):
    allowed = {"Requested", "Confirmed", "Completed", "Cancelled"}
    if status not in allowed:
        raise HTTPException(status_code=400, detail=f"Status must be one of: {allowed}")
    with get_conn() as conn:
        conn.execute(
            "UPDATE visits SET status = ?, field_notes = ? WHERE id = ?",
            (status, field_notes, visit_id),
        )
    return {"status": "updated", "visit_id": visit_id}
