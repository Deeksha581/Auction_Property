from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from server.db import get_conn
from server.schemas import KycAdminDecision, ListingUpdateRequest
from server.security import require_admin

router = APIRouter(prefix="/api/admin", tags=["admin"])


# ── KYC Review Queue ──────────────────────────────────────────────────────────

@router.get("/kyc/queue")
def kyc_queue(status: Optional[str] = Query(default="under_review"), _admin=Depends(require_admin)):
    with get_conn() as conn:
        if status and status != "all":
            rows = conn.execute(
                """
                SELECT id, mobile, full_name, email, pan_number, face_photo_path,
                       kyc_status, legal_check_status, legal_check_summary,
                       kyc_submitted_at, kyc_verified_at, created_at
                FROM users WHERE kyc_status = ?
                ORDER BY kyc_submitted_at DESC
                """,
                (status,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, mobile, full_name, email, pan_number, face_photo_path,
                       kyc_status, legal_check_status, legal_check_summary,
                       kyc_submitted_at, kyc_verified_at, created_at
                FROM users WHERE kyc_status IS NOT NULL
                ORDER BY kyc_submitted_at DESC
                """
            ).fetchall()
    return [dict(r) for r in rows]


@router.post("/kyc/decide")
def decide_kyc(payload: KycAdminDecision, admin=Depends(require_admin)):
    allowed = {"verified", "rejected"}
    if payload.decision not in allowed:
        raise HTTPException(status_code=400, detail=f"Decision must be one of: {allowed}")

    now = datetime.now(timezone.utc).isoformat()
    actor = admin["mobile"] if admin else "admin"

    with get_conn() as conn:
        user = conn.execute("SELECT id, mobile, pan_number, full_name FROM users WHERE mobile = ?", (payload.mobile,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="User not found.")

        conn.execute(
            """
            UPDATE users SET kyc_status = ?, kyc_verified_at = ?, kyc_rejection_reason = ?
            WHERE mobile = ?
            """,
            (payload.decision, now if payload.decision == "verified" else None, payload.reason, payload.mobile),
        )
        conn.execute(
            """
            INSERT INTO audit_logs (actor_mobile, action, entity_type, entity_id, details, ip_address, created_at)
            VALUES (?, ?, 'user', ?, ?, '', ?)
            """,
            (actor, f"kyc_{payload.decision}", payload.mobile,
             f"PAN={user['pan_number']} Name={user['full_name']} Reason={payload.reason or 'None'}", now),
        )
        # Notify the user
        msg = (
            "Your KYC has been verified. ✅ You can now access all features including live bidding."
            if payload.decision == "verified"
            else f"Your KYC was not approved. ❌ Reason: {payload.reason or 'Please contact support.'}"
        )
        conn.execute(
            """
            INSERT INTO notifications (mobile, ntype, title, body, created_at)
            VALUES (?, 'kyc_decision', ?, ?, ?)
            """,
            (payload.mobile, "KYC " + ("Approved ✓" if payload.decision == "verified" else "Rejected ✗"), msg, now),
        )

    return {"status": "updated", "mobile": payload.mobile, "decision": payload.decision}


# ── Listing Moderation ────────────────────────────────────────────────────────

@router.patch("/listings/{listing_id}")
def admin_update_listing(listing_id: int, payload: ListingUpdateRequest, admin=Depends(require_admin)):
    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="Nothing to update.")

    set_clause = ", ".join(f"{k} = ?" for k in updates)
    with get_conn() as conn:
        conn.execute(
            f"UPDATE listings SET {set_clause} WHERE id = ?",
            list(updates.values()) + [listing_id],
        )
    return {"status": "updated", "listing_id": listing_id}


@router.delete("/listings/{listing_id}")
def admin_delete_listing(listing_id: int, admin=Depends(require_admin)):
    with get_conn() as conn:
        row = conn.execute("SELECT id FROM listings WHERE id = ?", (listing_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Listing not found.")
        conn.execute("DELETE FROM listings WHERE id = ?", (listing_id,))
    return {"status": "deleted", "listing_id": listing_id}


# ── User Management ───────────────────────────────────────────────────────────

@router.get("/users")
def list_users(
    role: Optional[str] = Query(default=None),
    kyc_status: Optional[str] = Query(default=None),
    _admin=Depends(require_admin),
):
    clauses, params = [], []
    if role:
        clauses.append("role = ?"); params.append(role)
    if kyc_status:
        clauses.append("kyc_status = ?"); params.append(kyc_status)

    sql = """
        SELECT id, mobile, full_name, email, role, kyc_status, legal_check_status,
               active_plan, plan_expires_at, created_at
        FROM users
    """
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY id DESC"

    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


@router.patch("/users/{mobile}/role")
def update_user_role(mobile: str, role: str, _admin=Depends(require_admin)):
    allowed = {"buyer", "partner", "staff", "admin"}
    if role not in allowed:
        raise HTTPException(status_code=400, detail=f"Role must be one of: {allowed}")
    with get_conn() as conn:
        conn.execute("UPDATE users SET role = ? WHERE mobile = ?", (role, mobile))
    return {"status": "updated", "mobile": mobile, "role": role}


@router.patch("/users/{mobile}/ban")
def ban_user(mobile: str, reason: str = "", _admin=Depends(require_admin)):
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        conn.execute("UPDATE users SET role = 'banned', ban_reason = ? WHERE mobile = ?", (reason, mobile))
        conn.execute(
            """
            INSERT INTO audit_logs (actor_mobile, action, entity_type, entity_id, details, ip_address, created_at)
            VALUES ('admin', 'user_banned', 'user', ?, ?, '', ?)
            """,
            (mobile, reason, now),
        )
    return {"status": "banned", "mobile": mobile}


# ── Analytics Dashboard ───────────────────────────────────────────────────────

@router.get("/analytics")
def analytics(_admin=Depends(require_admin)):
    with get_conn() as conn:
        total_listings = conn.execute("SELECT COUNT(*) AS c FROM listings").fetchone()["c"]
        live_listings = conn.execute("SELECT COUNT(*) AS c FROM listings WHERE status = 'Live Bidding'").fetchone()["c"]
        upcoming_listings = conn.execute("SELECT COUNT(*) AS c FROM listings WHERE status = 'Upcoming'").fetchone()["c"]
        total_users = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        verified_users = conn.execute("SELECT COUNT(*) AS c FROM users WHERE kyc_status = 'verified'").fetchone()["c"]
        pending_kyc = conn.execute("SELECT COUNT(*) AS c FROM users WHERE kyc_status = 'under_review'").fetchone()["c"]
        total_bids = conn.execute("SELECT COUNT(*) AS c FROM bids").fetchone()["c"]
        total_enquiries = conn.execute("SELECT COUNT(*) AS c FROM enquiries").fetchone()["c"]
        new_enquiries = conn.execute("SELECT COUNT(*) AS c FROM enquiries WHERE follow_up_status = 'New'").fetchone()["c"]
        total_revenue = conn.execute(
            "SELECT COALESCE(SUM(amount_inr), 0) AS t FROM payments WHERE status IN ('paid', 'paid_demo')"
        ).fetchone()["t"]
        subscriptions_by_plan = conn.execute(
            "SELECT active_plan, COUNT(*) AS cnt FROM users WHERE active_plan != 'free' GROUP BY active_plan"
        ).fetchall()
        top_areas = conn.execute(
            "SELECT public_area, COUNT(*) AS cnt FROM listings GROUP BY public_area ORDER BY cnt DESC LIMIT 5"
        ).fetchall()
        recent_bids = conn.execute(
            """
            SELECT b.id, b.listing_id, b.amount, b.created_at,
                   SUBSTR(b.bidder_mobile, -4) AS bidder_last4,
                   l.title
            FROM bids b JOIN listings l ON b.listing_id = l.id
            ORDER BY b.id DESC LIMIT 10
            """
        ).fetchall()

    return {
        "listings": {
            "total": total_listings,
            "live": live_listings,
            "upcoming": upcoming_listings,
        },
        "users": {
            "total": total_users,
            "kyc_verified": verified_users,
            "kyc_pending": pending_kyc,
        },
        "bids": {"total": total_bids},
        "enquiries": {"total": total_enquiries, "new": new_enquiries},
        "revenue_inr": total_revenue,
        "subscriptions_by_plan": [dict(r) for r in subscriptions_by_plan],
        "top_areas": [dict(r) for r in top_areas],
        "recent_bids": [dict(r) for r in recent_bids],
    }


# ── Audit Log ─────────────────────────────────────────────────────────────────

@router.get("/audit-logs")
def get_audit_logs(limit: int = 100, _admin=Depends(require_admin)):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


# ── Foreclosure Sync Trigger ──────────────────────────────────────────────────

@router.post("/sync-foreclosure")
def trigger_foreclosure_sync(
    dry_run: bool = False,
    _admin=Depends(require_admin),
):
    """
    Manually trigger a foreclosure portal sync.
    Pass ?dry_run=true to test without writing to DB.
    """
    from server.workers.foreclosure_sync import run_sync
    result = run_sync(dry_run=dry_run)
    return result
