from datetime import datetime, timezone

from fastapi import APIRouter, Depends

from server.db import get_conn
from server.security import require_user

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("")
def get_notifications(user=Depends(require_user)):
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT * FROM notifications
            WHERE mobile = ? OR mobile = 'all'
            ORDER BY id DESC LIMIT 50
            """,
            (user["mobile"],),
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/{notification_id}/read")
def mark_read(notification_id: int, user=Depends(require_user)):
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        conn.execute(
            "UPDATE notifications SET read_at = ? WHERE id = ? AND mobile = ?",
            (now, notification_id, user["mobile"]),
        )
    return {"status": "read", "notification_id": notification_id}


@router.post("/read-all")
def mark_all_read(user=Depends(require_user)):
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        conn.execute(
            "UPDATE notifications SET read_at = ? WHERE mobile = ? AND read_at IS NULL",
            (now, user["mobile"]),
        )
    return {"status": "all_read"}
