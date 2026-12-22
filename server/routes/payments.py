"""
Payments Route
==============
Handles Razorpay order creation, webhook verification, and subscription activation.

DEMO MODE: When RAZORPAY_KEY_ID is blank, orders are marked paid_demo instantly.
LIVE MODE: Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET in .env.

HOW TO GO LIVE:
  1. Create Razorpay account at https://razorpay.com
  2. Get API keys from Dashboard → Settings → API Keys
  3. Set RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET, RAZORPAY_WEBHOOK_SECRET in .env
  4. Configure webhook URL: https://yourdomain.com/api/payments/webhook
  5. The _verify_razorpay_signature() function handles HMAC verification automatically
"""

import hashlib
import hmac
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request

from server.config import settings
from server.db import get_conn
from server.schemas import PaymentOrderRequest, PaymentVerifyRequest
from server.security import require_user, require_admin

router = APIRouter(prefix="/api/payments", tags=["payments"])

PLAN_CATALOG = {
    "basic_buyer": {"name": "Basic Buyer", "price_inr": 999, "duration_days": 30},
    "pro_auction_pass": {"name": "Pro Auction Pass", "price_inr": 2499, "duration_days": 30},
    "investor_annual": {"name": "Investor Annual", "price_inr": 19999, "duration_days": 365},
}


def _create_razorpay_order(amount_paise: int, receipt: str) -> dict:
    """
    TODO: Replace with real Razorpay order creation when keys are configured.

    import razorpay
    client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
    order = client.order.create({
        "amount": amount_paise,
        "currency": "INR",
        "receipt": receipt,
        "payment_capture": 1,
    })
    return {"id": order["id"], "amount": order["amount"], "currency": "INR", "status": "created"}
    """
    # DEMO: return a fake order
    return {
        "id": f"order_demo_{uuid.uuid4().hex[:12]}",
        "amount": amount_paise,
        "currency": "INR",
        "status": "created",
        "demo": True,
    }


def _verify_razorpay_signature(order_id: str, payment_id: str, signature: str) -> bool:
    """Verify Razorpay HMAC-SHA256 webhook signature."""
    if not settings.RAZORPAY_WEBHOOK_SECRET and not settings.RAZORPAY_KEY_SECRET:
        return True  # DEMO mode — always pass
    secret = (settings.RAZORPAY_WEBHOOK_SECRET or settings.RAZORPAY_KEY_SECRET).encode()
    body = f"{order_id}|{payment_id}".encode()
    expected = hmac.new(secret, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


@router.post("/order")
def create_order(payload: PaymentOrderRequest, user=Depends(require_user)):
    if user["mobile"] != payload.mobile and user.get("role") not in ("admin", "staff"):
        raise HTTPException(status_code=403, detail="Cannot create order for another user.")

    now = datetime.now(timezone.utc).isoformat()
    receipt = f"rcpt_{uuid.uuid4().hex[:10]}"

    if settings.RAZORPAY_KEY_ID:
        order = _create_razorpay_order(payload.amount_inr * 100, receipt)
        status = "created"
    else:
        # DEMO: auto-approve
        order = _create_razorpay_order(payload.amount_inr * 100, receipt)
        status = "paid_demo"

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO payments (order_id, mobile, purpose, plan_key, listing_id, amount_inr, method, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (order["id"], payload.mobile, payload.purpose, payload.plan_key,
             payload.listing_id, payload.amount_inr, payload.method, status, now),
        )
        conn.commit()

    # In demo mode, auto-process payment
    if status == "paid_demo":
        # Handle subscription activation
        if payload.plan_key in PLAN_CATALOG:
            days = PLAN_CATALOG[payload.plan_key]["duration_days"]
            expires_at = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()
            with get_conn() as conn:
                conn.execute(
                    "UPDATE users SET active_plan = ?, plan_expires_at = ? WHERE mobile = ?",
                    (payload.plan_key, expires_at, payload.mobile),
                )
        
        # Handle EMD payment
        if payload.purpose == "emd" and payload.listing_id:
            # Get the payment ID we just created
            with get_conn() as conn:
                payment_row = conn.execute(
                    "SELECT id FROM payments WHERE order_id = ?", (order["id"],)
                ).fetchone()
                
                if payment_row:
                    # Create EMD record
                    conn.execute(
                        """INSERT OR REPLACE INTO emd_payments 
                           (listing_id, mobile, payment_id, amount, status, verified_at, created_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (payload.listing_id, payload.mobile, payment_row["id"], 
                         payload.amount_inr, "verified", now, now)
                    )
                    conn.commit()

    return {
        "order_id": order["id"],
        "amount_inr": payload.amount_inr,
        "razorpay_key": settings.RAZORPAY_KEY_ID or "demo",
        "currency": "INR",
        "status": status,
        "demo_mode": not bool(settings.RAZORPAY_KEY_ID),
    }


@router.post("/verify")
def verify_payment(payload: PaymentVerifyRequest, user=Depends(require_user)):
    if not _verify_razorpay_signature(
        payload.razorpay_order_id, payload.razorpay_payment_id, payload.razorpay_signature
    ):
        raise HTTPException(status_code=400, detail="Payment signature verification failed.")

    now = datetime.now(timezone.utc).isoformat()

    with get_conn() as conn:
        payment = conn.execute(
            "SELECT * FROM payments WHERE order_id = ?", (payload.razorpay_order_id,)
        ).fetchone()
        if not payment:
            raise HTTPException(status_code=404, detail="Order not found.")

        conn.execute(
            "UPDATE payments SET gateway_payment_id = ?, status = 'paid' WHERE order_id = ?",
            (payload.razorpay_payment_id, payload.razorpay_order_id),
        )
        payment = dict(payment)

    # Activate subscription if purpose is subscription
    if payment["purpose"] == "subscription" and payment["plan_key"] in PLAN_CATALOG:
        days = PLAN_CATALOG[payment["plan_key"]]["duration_days"]
        expires_at = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()
        with get_conn() as conn:
            conn.execute(
                "UPDATE users SET active_plan = ?, plan_expires_at = ? WHERE mobile = ?",
                (payment["plan_key"], expires_at, payment["mobile"]),
            )
    
    # Handle EMD payment
    if payment["purpose"] == "emd" and payment["listing_id"]:
        with get_conn() as conn:
            payment_id = conn.execute(
                "SELECT id FROM payments WHERE order_id = ?", (payload.razorpay_order_id,)
            ).fetchone()["id"]
            conn.execute(
                """INSERT OR REPLACE INTO emd_payments 
                   (listing_id, mobile, payment_id, amount, status, verified_at, created_at)
                   VALUES (?, ?, ?, ?, 'verified', ?, ?)""",
                (payment["listing_id"], payment["mobile"], payment_id, 
                 payment["amount_inr"], now, now)
            )
            conn.commit()

    return {"status": "paid", "order_id": payload.razorpay_order_id, "payment_id": payload.razorpay_payment_id}


@router.post("/webhook")
async def razorpay_webhook(request: Request):
    """Razorpay sends payment events here. Configure this URL in Razorpay Dashboard."""
    body = await request.body()
    sig = request.headers.get("X-Razorpay-Signature", "")

    if settings.RAZORPAY_WEBHOOK_SECRET:
        expected = hmac.new(
            settings.RAZORPAY_WEBHOOK_SECRET.encode(), body, hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected, sig):
            raise HTTPException(status_code=400, detail="Invalid webhook signature.")

    import json
    event = json.loads(body)
    if event.get("event") == "payment.captured":
        payment_entity = event.get("payload", {}).get("payment", {}).get("entity", {})
        order_id = payment_entity.get("order_id", "")
        payment_id = payment_entity.get("id", "")
        now = datetime.now(timezone.utc).isoformat()

        with get_conn() as conn:
            payment = conn.execute("SELECT * FROM payments WHERE order_id = ?", (order_id,)).fetchone()
            if payment:
                conn.execute(
                    "UPDATE payments SET gateway_payment_id = ?, status = 'paid' WHERE order_id = ?",
                    (payment_id, order_id),
                )
                p = dict(payment)
                if p["purpose"] == "subscription" and p["plan_key"] in PLAN_CATALOG:
                    days = PLAN_CATALOG[p["plan_key"]]["duration_days"]
                    exp = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()
                    conn.execute(
                        "UPDATE users SET active_plan = ?, plan_expires_at = ? WHERE mobile = ?",
                        (p["plan_key"], exp, p["mobile"]),
                    )

    return {"status": "ok"}


@router.get("/history")
def payment_history(user=Depends(require_user)):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM payments WHERE mobile = ? ORDER BY id DESC",
            (user["mobile"],),
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/all")
def all_payments(_admin=Depends(require_admin)):
    """Admin: list all payments across all users."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM payments ORDER BY id DESC LIMIT 500"
        ).fetchall()
    return [dict(r) for r in rows]
