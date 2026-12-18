import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Header
import jwt

from server.config import settings
from server.db import get_conn


def hash_otp(otp_code: str) -> str:
    return hmac.new(
        settings.JWT_SECRET.encode("utf-8"),
        otp_code.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_otp_hash(otp_code: str, otp_hash: str) -> bool:
    return hmac.compare_digest(hash_otp(otp_code), otp_hash or "")


def create_access_token(mobile: str, role: str = "buyer") -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": mobile,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def get_optional_user(authorization: Optional[str] = Header(default=None)):
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        mobile = payload.get("sub")
        if not mobile:
            return None
        with get_conn() as conn:
            row = conn.execute("SELECT * FROM users WHERE mobile = ?", (mobile,)).fetchone()
            return dict(row) if row else None
    except jwt.PyJWTError:
        return None


def require_user(user=Depends(get_optional_user)):
    if not user or not user.get("otp_verified"):
        raise HTTPException(status_code=401, detail="Login with OTP required.")
    return user


def require_admin(x_admin_key: Optional[str] = Header(default=None), user=Depends(get_optional_user)):
    if x_admin_key and hmac.compare_digest(x_admin_key, settings.ADMIN_KEY):
        return user or {"mobile": "admin", "role": "admin"}
    if user and user.get("role") in ("admin", "staff"):
        return user
    raise HTTPException(status_code=403, detail="Admin or staff access required.")


def has_permission(user: Optional[dict], permission: str) -> bool:
    if not user:
        return False
    if user.get("role") in ("admin", "staff"):
        return True
    plan = user.get("active_plan") or "free"
    perms = settings.PLAN_PERMISSIONS.get(plan, settings.PLAN_PERMISSIONS["free"])
    return bool(perms.get(permission, False))