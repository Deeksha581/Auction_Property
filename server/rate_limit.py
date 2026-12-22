# Rate Limiting Utilities for BidBengaluru

from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import HTTPException, Request

from server.db import get_conn


def check_otp_rate_limit(mobile: str) -> None:
    """
    Check OTP rate limit: max 3 requests per 10 minutes per mobile.
    Raises HTTPException 429 if limit exceeded.
    """
    now = datetime.now(timezone.utc)
    window_start = (now - timedelta(minutes=10)).isoformat()
    
    with get_conn() as conn:
        # Get or create rate limit record
        record = conn.execute(
            "SELECT * FROM otp_rate_limits WHERE mobile = ?",
            (mobile,)
        ).fetchone()
        
        if not record:
            # First request - create record
            conn.execute(
                """INSERT INTO otp_rate_limits (mobile, attempts, window_start, locked_until)
                   VALUES (?, 1, ?, NULL)""",
                (mobile, now.isoformat())
            )
            conn.commit()
            return
        
        # Check if locked
        if record["locked_until"]:
            locked_until = datetime.fromisoformat(record["locked_until"])
            if locked_until > now:
                remaining = int((locked_until - now).total_seconds() / 60)
                raise HTTPException(
                    status_code=429,
                    detail=f"Too many OTP requests. Try again in {remaining} minutes."
                )
        
        # Check if window expired - reset counter
        record_window_start = datetime.fromisoformat(record["window_start"])
        if record_window_start < datetime.fromisoformat(window_start):
            conn.execute(
                """UPDATE otp_rate_limits 
                   SET attempts = 1, window_start = ?, locked_until = NULL 
                   WHERE mobile = ?""",
                (now.isoformat(), mobile)
            )
            conn.commit()
            return
        
        # Increment counter
        attempts = record["attempts"] + 1
        
        if attempts > 3:
            # Lock for 10 minutes
            locked_until = (now + timedelta(minutes=10)).isoformat()
            conn.execute(
                """UPDATE otp_rate_limits 
                   SET attempts = ?, locked_until = ? 
                   WHERE mobile = ?""",
                (attempts, locked_until, mobile)
            )
            conn.commit()
            raise HTTPException(
                status_code=429,
                detail="Too many OTP requests. Try again in 10 minutes."
            )
        
        # Update attempts
        conn.execute(
            "UPDATE otp_rate_limits SET attempts = ? WHERE mobile = ?",
            (attempts, mobile)
        )
        conn.commit()


# In-memory IP rate limiting (for login attempts)
# In production, use Redis for distributed rate limiting
_login_attempts: dict = {}  # {ip: {'count': int, 'window_start': datetime}}


def check_login_rate_limit(request: Request) -> None:
    """
    Check login rate limit: max 10 attempts per hour per IP.
    Raises HTTPException 429 if limit exceeded.
    """
    client_ip = request.client.host if request.client else "unknown"
    now = datetime.now(timezone.utc)
    window_duration = timedelta(hours=1)
    
    if client_ip not in _login_attempts:
        _login_attempts[client_ip] = {
            'count': 1,
            'window_start': now
        }
        return
    
    record = _login_attempts[client_ip]
    window_start = record['window_start']
    
    # Check if window expired - reset counter
    if now - window_start > window_duration:
        _login_attempts[client_ip] = {
            'count': 1,
            'window_start': now
        }
        return
    
    # Increment counter
    record['count'] += 1
    
    if record['count'] > 10:
        remaining = int((window_duration - (now - window_start)).total_seconds() / 60)
        raise HTTPException(
            status_code=429,
            detail=f"Too many login attempts from your IP. Try again in {remaining} minutes."
        )


def cleanup_login_rate_limits() -> None:
    """
    Cleanup old IP rate limit records (called periodically).
    Remove entries older than 1 hour.
    """
    now = datetime.now(timezone.utc)
    window_duration = timedelta(hours=1)
    
    expired_ips = [
        ip for ip, record in _login_attempts.items()
        if now - record['window_start'] > window_duration
    ]
    
    for ip in expired_ips:
        del _login_attempts[ip]
