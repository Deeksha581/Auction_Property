from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException

from server.config import settings
from server.db import get_conn
from server.schemas import SubscriptionUpgradeRequest
from server.security import require_user

router = APIRouter(prefix="/api/subscriptions", tags=["subscriptions"])

PLAN_CATALOG = {
    "free": {"name": "Free Explorer", "price_inr": 0, "duration_days": 0},
    "basic_buyer": {"name": "Basic Buyer (Map & Location)", "price_inr": 999, "duration_days": 30},
    "pro_auction_pass": {"name": "Pro Auction Pass", "price_inr": 2499, "duration_days": 30},
    "investor_annual": {"name": "Investor Annual", "price_inr": 19999, "duration_days": 365},
}


@router.get("/plans")
def get_plans():
    plans = []
    for key, meta in PLAN_CATALOG.items():
        plans.append({
            "plan_key": key,
            **meta,
            "permissions": settings.PLAN_PERMISSIONS.get(key, {}),
        })
    return plans


@router.post("/activate")
def activate_subscription(payload: SubscriptionUpgradeRequest, user=Depends(require_user)):
    plan_key = (payload.plan_key or "").strip()
    if plan_key not in PLAN_CATALOG or plan_key == "free":
        raise HTTPException(status_code=400, detail="Invalid subscription plan.")

    target_mobile = payload.mobile.strip()
    if user["mobile"] != target_mobile and user.get("role") not in ("admin", "staff"):
        raise HTTPException(status_code=403, detail="Cannot activate subscription for another user.")

    days = payload.duration_days or PLAN_CATALOG[plan_key]["duration_days"] or 30
    now = datetime.now(timezone.utc)
    expires_at = (now + timedelta(days=days)).isoformat()

    with get_conn() as conn:
        conn.execute(
            "UPDATE users SET active_plan = ?, plan_expires_at = ? WHERE mobile = ?",
            (plan_key, expires_at, target_mobile),
        )

    return {
        "status": "active",
        "mobile": target_mobile,
        "active_plan": plan_key,
        "expires_at": expires_at,
        "permissions": settings.PLAN_PERMISSIONS.get(plan_key, {}),
    }