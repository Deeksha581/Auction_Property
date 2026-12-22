import hashlib
import hmac
import uuid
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


def create_access_token(mobile: str, role: str = "buyer", kyc_status: str = None, active_plan: str = None) -> dict:
    """Create a short-lived access token (15 minutes).
    
    Returns dict with:
        - token: JWT string
        - jti: unique token ID for blacklist tracking
        - expires_at: ISO timestamp
    """
    now = datetime.now(timezone.utc)
    jti = str(uuid.uuid4())
    expires_at = now + timedelta(minutes=15)  # 15-minute expiry for access tokens
    
    payload = {
        "sub": mobile,
        "role": role,
        "kyc_status": kyc_status,
        "active_plan": active_plan,
        "jti": jti,
        "token_type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    return {
        "token": token,
        "jti": jti,
        "expires_at": expires_at.isoformat(),
    }


def create_refresh_token(mobile: str) -> dict:
    """Create a long-lived refresh token (7 days).
    
    Returns dict with:
        - token: JWT string
        - jti: unique token ID for blacklist tracking
        - expires_at: ISO timestamp
    """
    now = datetime.now(timezone.utc)
    jti = str(uuid.uuid4())
    expires_at = now + timedelta(days=7)  # 7-day expiry for refresh tokens
    
    payload = {
        "sub": mobile,
        "jti": jti,
        "token_type": "refresh",
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    return {
        "token": token,
        "jti": jti,
        "expires_at": expires_at.isoformat(),
    }


def is_token_blacklisted(jti: str) -> bool:
    """Check if a token JTI is in the blacklist."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM token_blacklist WHERE jti = ? LIMIT 1",
            (jti,)
        ).fetchone()
        return row is not None


def blacklist_token(jti: str, mobile: str, token_type: str, reason: str, expires_at: str):
    """Add a token to the blacklist."""
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        conn.execute(
            """INSERT OR IGNORE INTO token_blacklist 
               (jti, mobile, token_type, reason, revoked_at, expires_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (jti, mobile, token_type, reason, now, expires_at)
        )
        conn.commit()


def get_optional_user(authorization: Optional[str] = Header(default=None)):
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        mobile = payload.get("sub")
        jti = payload.get("jti")
        
        if not mobile:
            return None
        
        # Check if token is blacklisted
        if jti and is_token_blacklisted(jti):
            return None
        
        with get_conn() as conn:
            row = conn.execute("SELECT * FROM users WHERE mobile = ?", (mobile,)).fetchone()
            return dict(row) if row else None
    except jwt.ExpiredSignatureError:
        return None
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