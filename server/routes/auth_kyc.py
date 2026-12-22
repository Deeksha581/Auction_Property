import base64
import random
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request, Depends

from server.config import settings
from server.db import get_conn
from server.rate_limit import check_otp_rate_limit, check_login_rate_limit
from server.schemas import (
    ConsentRequest, KycSubmitRequest, OtpSendRequest, OtpVerifyRequest, ProfileUpdateRequest
)
from server.security import (
    create_access_token, create_refresh_token, hash_otp, verify_otp_hash,
    blacklist_token, require_user
)
from server.services.kyc_provider import verify_pan, check_liveness, validate_pan_format
from server.services.legal_check import run_legal_check
from server.services.sms_otp import send_otp

router = APIRouter(prefix="/api", tags=["auth-kyc"])

PAN_REGEX = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")


def _clean_mobile(mobile: str) -> str:
    digits = re.sub(r"\D", "", mobile or "")
    if len(digits) < 10:
        raise HTTPException(status_code=400, detail="Enter a valid 10-digit mobile number.")
    return digits[-10:]


@router.post("/auth/send-otp")
async def send_otp_route(payload: OtpSendRequest):
    mobile = _clean_mobile(payload.mobile)
    
    # Rate limiting: max 3 OTP requests per 10 minutes
    check_otp_rate_limit(mobile)
    
    otp_code = f"{random.randint(100000, 999999)}"
    now = datetime.now(timezone.utc)
    expires_at = (now + timedelta(minutes=settings.OTP_EXPIRE_MINUTES)).isoformat()

    with get_conn() as conn:
        existing = conn.execute("SELECT id FROM users WHERE mobile = ?", (mobile,)).fetchone()
        if existing:
            conn.execute(
                "UPDATE users SET otp_hash = ?, otp_expires_at = ? WHERE mobile = ?",
                (hash_otp(otp_code), expires_at, mobile),
            )
        else:
            conn.execute(
                """
                INSERT INTO users (mobile, otp_hash, otp_expires_at, otp_verified, created_at)
                VALUES (?, ?, ?, 0, ?)
                """,
                (mobile, hash_otp(otp_code), expires_at, now.isoformat()),
            )

    sms_sent = await send_otp(mobile, otp_code)

    response = {
        "status": "otp_sent",
        "mobile": mobile,
        "expires_in_minutes": settings.OTP_EXPIRE_MINUTES,
        "sms_sent": sms_sent,
    }
    # In demo mode expose OTP in response (remove this in production with real SMS)
    if not sms_sent:
        response["demo_otp"] = otp_code
        response["demo_note"] = "SMS not configured â€” OTP shown here for development only"
    return response


@router.post("/auth/verify-otp")
def verify_otp(payload: OtpVerifyRequest, request: Request):
    # Rate limiting: max 10 login attempts per hour per IP
    check_login_rate_limit(request)
    
    mobile = _clean_mobile(payload.mobile)
    now = datetime.now(timezone.utc)

    with get_conn() as conn:
        user = conn.execute("SELECT * FROM users WHERE mobile = ?", (mobile,)).fetchone()
        if not user or not user["otp_hash"] or not user["otp_expires_at"]:
            raise HTTPException(status_code=400, detail="Request an OTP first.")
        if datetime.fromisoformat(user["otp_expires_at"]) < now:
            raise HTTPException(status_code=400, detail="OTP expired. Request a new OTP.")
        if not verify_otp_hash(payload.otp_code.strip(), user["otp_hash"]):
            raise HTTPException(status_code=400, detail="Invalid OTP code.")

        conn.execute(
            "UPDATE users SET otp_verified = 1, otp_hash = NULL, otp_expires_at = NULL WHERE mobile = ?",
            (mobile,),
        )
        updated = dict(conn.execute("SELECT * FROM users WHERE mobile = ?", (mobile,)).fetchone())

    # Create both access and refresh tokens
    access_data = create_access_token(
        mobile=updated["mobile"],
        role=updated["role"],
        kyc_status=updated["kyc_status"],
        active_plan=updated["active_plan"]
    )
    refresh_data = create_refresh_token(mobile=updated["mobile"])
    
    return {
        "access_token": access_data["token"],
        "refresh_token": refresh_data["token"],
        "token_type": "bearer",
        "expires_in": 900,  # 15 minutes in seconds
        "mobile": updated["mobile"],
        "role": updated["role"],
        "kyc_status": updated["kyc_status"],
        "legal_check_status": updated.get("legal_check_status", "not_started"),
        "active_plan": updated["active_plan"],
        "full_name": updated.get("full_name", ""),
    }


@router.post("/auth/refresh")
def refresh_tokens(request: Request):
    """
    Refresh endpoint: validates refresh token, blacklists it, issues new access + refresh tokens.
    
    Expects: Authorization: Bearer <refresh_token>
    Returns: new access_token and refresh_token
    """
    auth_header = request.headers.get("authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Refresh token required")
    
    refresh_token = auth_header.split(" ", 1)[1].strip()
    
    try:
        import jwt
        from server.config import settings
        
        # Decode and validate refresh token
        payload = jwt.decode(refresh_token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        mobile = payload.get("sub")
        jti = payload.get("jti")
        token_type = payload.get("token_type")
        exp_timestamp = payload.get("exp")
        
        if not mobile or not jti or token_type != "refresh":
            raise HTTPException(status_code=401, detail="Invalid refresh token")
        
        # Check if already blacklisted
        from server.security import is_token_blacklisted
        if is_token_blacklisted(jti):
            raise HTTPException(status_code=401, detail="Refresh token has been revoked")
        
        # Get user data
        with get_conn() as conn:
            user = conn.execute("SELECT * FROM users WHERE mobile = ?", (mobile,)).fetchone()
            if not user or not user["otp_verified"]:
                raise HTTPException(status_code=401, detail="User not found or not verified")
            user = dict(user)
        
        # Blacklist the old refresh token
        expires_at = datetime.fromtimestamp(exp_timestamp, tz=timezone.utc).isoformat()
        blacklist_token(jti, mobile, "refresh", "refreshed", expires_at)
        
        # Issue new tokens
        access_data = create_access_token(
            mobile=user["mobile"],
            role=user["role"],
            kyc_status=user["kyc_status"],
            active_plan=user["active_plan"]
        )
        refresh_data = create_refresh_token(mobile=user["mobile"])
        
        return {
            "access_token": access_data["token"],
            "refresh_token": refresh_data["token"],
            "token_type": "bearer",
            "expires_in": 900,
        }
    
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Refresh token expired. Please login again.")
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid refresh token")


@router.post("/auth/logout")
def logout(request: Request, user=Depends(require_user)):
    """
    Logout: blacklist both access and refresh tokens.
    
    Expects: Authorization: Bearer <access_token>
    Optional: X-Refresh-Token header with refresh token to blacklist both
    """
    import jwt
    from server.config import settings
    
    auth_header = request.headers.get("authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Access token required")
    
    access_token = auth_header.split(" ", 1)[1].strip()
    
    try:
        # Decode access token to get jti and expiry
        payload = jwt.decode(access_token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        access_jti = payload.get("jti")
        access_exp = payload.get("exp")
        mobile = payload.get("sub")
        
        if access_jti and access_exp:
            expires_at = datetime.fromtimestamp(access_exp, tz=timezone.utc).isoformat()
            blacklist_token(access_jti, mobile, "access", "logout", expires_at)
        
        # Also blacklist refresh token if provided
        refresh_token_header = request.headers.get("x-refresh-token")
        if refresh_token_header:
            try:
                refresh_payload = jwt.decode(refresh_token_header, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
                refresh_jti = refresh_payload.get("jti")
                refresh_exp = refresh_payload.get("exp")
                
                if refresh_jti and refresh_exp:
                    expires_at = datetime.fromtimestamp(refresh_exp, tz=timezone.utc).isoformat()
                    blacklist_token(refresh_jti, mobile, "refresh", "logout", expires_at)
            except jwt.PyJWTError:
                pass  # Ignore invalid refresh token during logout
        
        return {"status": "logged_out", "message": "Tokens have been revoked"}
    
    except jwt.PyJWTError:
        # Even if token is invalid, consider logout successful
        return {"status": "logged_out"}


@router.post("/kyc/submit")
async def submit_kyc(payload: KycSubmitRequest, request: Request):
    """
    Live camera KYC submission:
    - Accepts base64 image captured by browser webcam (face-api.js liveness)
    - Validates PAN format
    - Calls PAN verification service (demo/live)
    - Calls legal background check service (demo/live)
    - Saves face image captured from webcam
    - Sets kyc_status = 'under_review' (admin reviews via /admin.html)
    """
    mobile = _clean_mobile(payload.mobile)
    pan = (payload.pan_number or "").strip().upper()

    if not validate_pan_format(pan):
        raise HTTPException(
            status_code=400,
            detail="Invalid PAN format. Expected format: ABCDE1234F (5 letters, 4 digits, 1 letter).",
        )

    # Decode the webcam-captured image (sent as base64 from face-api.js)
    b64_data = payload.face_image_base64 or ""
    if "," in b64_data:
        b64_data = b64_data.split(",", 1)[1]

    try:
        raw_bytes = base64.b64decode(b64_data, validate=True)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid camera capture. Please try again.")

    if len(raw_bytes) < 1000:
        raise HTTPException(
            status_code=400,
            detail="Camera capture is too small. Ensure your face is clearly visible and well-lit.",
        )

    # Save webcam capture
    ts = int(datetime.now(timezone.utc).timestamp())
    filename = f"kyc_{mobile}_{ts}.jpg"
    out_path = settings.KYC_DIR / filename
    out_path.write_bytes(raw_bytes)

    liveness_score = payload.liveness_score if payload.liveness_score is not None else 0.9
    liveness_result = await check_liveness(float(liveness_score))

    if not liveness_result["live"]:
        raise HTTPException(
            status_code=400,
            detail=liveness_result["message"],
        )

    # PAN verification
    with get_conn() as conn:
        user = conn.execute("SELECT * FROM users WHERE mobile = ?", (mobile,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="User not found. Complete OTP verification first.")
        full_name = user["full_name"] or ""

    pan_result = await verify_pan(pan, full_name)

    if not pan_result["valid"]:
        raise HTTPException(status_code=400, detail=pan_result["message"])

    # Legal / court case background check
    legal_result = await run_legal_check(pan, full_name, mobile)

    # Determine overall KYC status
    if legal_result["status"] == "flagged":
        kyc_status = "flagged"
    else:
        kyc_status = "under_review"  # Always goes to admin queue

    now = datetime.now(timezone.utc).isoformat()
    ip = request.client.host if request.client else ""

    with get_conn() as conn:
        conn.execute(
            """
            UPDATE users
            SET pan_number = ?, face_photo_path = ?, kyc_status = ?,
                legal_check_status = ?, legal_check_summary = ?,
                kyc_submitted_at = ?
            WHERE mobile = ?
            """,
            (
                pan,
                str(out_path),
                kyc_status,
                legal_result["status"],
                legal_result["summary"],
                now,
                mobile,
            ),
        )
        # Audit log
        conn.execute(
            """
            INSERT INTO audit_logs (actor_mobile, action, entity_type, entity_id, details, ip_address, created_at)
            VALUES (?, 'kyc_submitted', 'user', ?, ?, ?, ?)
            """,
            (mobile, mobile, f"PAN={pan} Legal={legal_result['status']}", ip, now),
        )
        # Create admin notification
        conn.execute(
            """
            INSERT INTO notifications (mobile, ntype, title, body, created_at)
            VALUES ('admin', 'kyc_review', 'New KYC Submission', ?, ?)
            """,
            (f"User {mobile} submitted KYC with PAN {pan}. Legal: {legal_result['status']}. Requires review.", now),
        )

    return {
        "status": kyc_status,
        "mobile": mobile,
        "pan_number": pan,
        "pan_verified": pan_result["status"],
        "liveness_passed": liveness_result["live"],
        "legal_check": legal_result,
        "face_captured": filename,
        "message": (
            "KYC submitted successfully. Your identity and background check is under review. "
            "You will receive an SMS once verification is complete (within 24â€“48 hours)."
        ),
    }


@router.get("/kyc/status/{mobile}")
def get_kyc_status(mobile: str):
    mobile = _clean_mobile(mobile)
    with get_conn() as conn:
        user = conn.execute(
            "SELECT kyc_status, legal_check_status, legal_check_summary, kyc_submitted_at, kyc_verified_at FROM users WHERE mobile = ?",
            (mobile,),
        ).fetchone()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    return dict(user)


@router.patch("/auth/profile")
def update_profile(payload: ProfileUpdateRequest):
    mobile = _clean_mobile(payload.mobile)
    updates = {}
    if payload.full_name is not None:
        updates["full_name"] = payload.full_name.strip()
    if payload.email is not None:
        updates["email"] = payload.email.strip()
    if payload.preferred_lang is not None and payload.preferred_lang in ("en", "kn"):
        updates["preferred_lang"] = payload.preferred_lang

    if not updates:
        raise HTTPException(status_code=400, detail="Nothing to update.")

    set_clause = ", ".join(f"{k} = ?" for k in updates)
    values = list(updates.values()) + [mobile]

    with get_conn() as conn:
        conn.execute(f"UPDATE users SET {set_clause} WHERE mobile = ?", values)
    return {"status": "updated", "mobile": mobile, **updates}


@router.post("/consents")
def record_consent(payload: ConsentRequest, request: Request):
    mobile = _clean_mobile(payload.mobile)
    now = datetime.now(timezone.utc).isoformat()
    ip = request.client.host if request.client else ""
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO consents (mobile, policy_type, policy_version, ip_address, accepted_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (mobile, payload.policy_type, payload.policy_version, ip, now),
        )
    return {"status": "recorded", "policy_type": payload.policy_type, "policy_version": payload.policy_version}


