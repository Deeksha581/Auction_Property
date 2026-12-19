"""
KYC Provider Service
====================
Handles PAN verification and face liveness checks.

DEMO MODE (default):
  - PAN: format-only validation (regex check)
  - Face: liveness score passed from browser (face-api.js)
  - Result: always returns "pending" for admin review

HOW TO REPLACE WITH REAL PROVIDERS
====================================

1. IDfy (https://idfy.com)
   - Set KYC_PROVIDER=idfy, KYC_API_KEY=<your_key>, KYC_API_SECRET=<your_secret>
   - PAN endpoint: POST https://eve.idfy.com/v3/tasks/sync/verify_with_source/ind_pan
   - Face match: POST https://eve.idfy.com/v3/tasks/sync/face_match
   - Replace _verify_pan_idfy() and _face_match_idfy() stubs below

2. Karza (https://karza.in)
   - Set KYC_PROVIDER=karza, KYC_API_KEY=<your_key>
   - PAN endpoint: POST https://karza.in/api/v2/pan
   - Replace _verify_pan_karza() stub below

3. Sandbox.co.in (https://sandbox.co.in)
   - Set KYC_PROVIDER=sandbox, KYC_API_KEY=<your_key>
   - PAN endpoint: POST https://api.sandbox.co.in/kyc/pan/verify
   - Replace _verify_pan_sandbox() stub below
"""

import re
import os

KYC_PROVIDER = os.getenv("KYC_PROVIDER", "demo")
KYC_API_KEY = os.getenv("KYC_API_KEY", "")
KYC_API_SECRET = os.getenv("KYC_API_SECRET", "")

PAN_REGEX = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")


def validate_pan_format(pan: str) -> bool:
    """Basic PAN format check — always available, no API needed."""
    return bool(PAN_REGEX.match((pan or "").strip().upper()))


async def verify_pan(pan: str, full_name: str = "") -> dict:
    """
    Verify PAN against government database.
    Also checks if the submitted full_name matches the name registered on the PAN.
    Returns: { valid: bool, name_match: bool|None, status: str, message: str }
    """
    pan = (pan or "").strip().upper()

    if not validate_pan_format(pan):
        return {
            "valid": False,
            "name_match": None,
            "status": "invalid_format",
            "message": "PAN format is invalid. Expected: 5 letters, 4 digits, 1 letter (e.g. ABCDE1234F).",
        }

    # Validate 4th character indicates taxpayer type
    # P = Individual, C = Company, H = HUF, F = Firm, A = AOP, B = BOI, G = Govt, J = AJP
    pan_type = pan[3].upper()
    if pan_type not in "PCFHBGJLTA":
        return {
            "valid": False,
            "name_match": None,
            "status": "invalid_format",
            "message": f"Invalid PAN: 4th character '{pan_type}' is not a valid taxpayer type.",
        }

    if KYC_PROVIDER == "idfy" and KYC_API_KEY:
        return await _verify_pan_idfy(pan, full_name)
    elif KYC_PROVIDER == "karza" and KYC_API_KEY:
        return await _verify_pan_karza(pan, full_name)
    elif KYC_PROVIDER == "sandbox" and KYC_API_KEY:
        return await _verify_pan_sandbox(pan, full_name)
    else:
        # DEMO: format is valid — tell user it's submitted for admin review
        # Name matching happens during admin KYC review
        return {
            "valid": True,
            "name_match": None,
            "status": "pending_verification",
            "message": (
                "PAN format valid. Your PAN details and face photo have been submitted. "
                "An admin will verify that the name on your PAN matches your captured photo. "
                "Status update within 24–48 hours."
            ),
        }


async def check_liveness(liveness_score: float) -> dict:
    """
    Evaluate liveness score from browser face-api.js.
    Score 0.0–1.0 from client. We accept >= 0.75 as live.
    """
    if liveness_score >= 0.75:
        return {"live": True, "score": liveness_score, "message": "Liveness check passed."}
    else:
        return {
            "live": False,
            "score": liveness_score,
            "message": "Liveness check failed. Please ensure good lighting and face the camera directly.",
        }


# ── STUB: Replace these with real API calls ───────────────────────────────────

async def _verify_pan_idfy(pan: str, full_name: str) -> dict:
    """
    TODO: Replace with real IDfy PAN API call.
    
    import httpx
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            "https://eve.idfy.com/v3/tasks/sync/verify_with_source/ind_pan",
            headers={"account-id": KYC_API_KEY, "api-key": KYC_API_SECRET},
            json={"id_number": pan, "get_name": True}
        )
        data = resp.json()
        matched = data.get("result", {}).get("source_output", {}).get("status") == "id_found"
        return {"valid": matched, "name_match": None, "status": "verified" if matched else "not_found", "message": ""}
    """
    return {
        "valid": True,
        "name_match": None,
        "status": "pending_verification",
        "message": "IDfy stub — configure KYC_API_KEY and uncomment real call.",
    }


async def _verify_pan_karza(pan: str, full_name: str) -> dict:
    """
    TODO: Replace with real Karza PAN API call.
    
    import httpx
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            "https://karza.in/api/v2/pan",
            headers={"x-karza-key": KYC_API_KEY},
            json={"pan": pan, "consent": "Y"}
        )
        data = resp.json()
        valid = data.get("statusCode") == 101
        return {"valid": valid, "name_match": None, "status": "verified" if valid else "not_found", "message": ""}
    """
    return {
        "valid": True,
        "name_match": None,
        "status": "pending_verification",
        "message": "Karza stub — configure KYC_API_KEY and uncomment real call.",
    }


async def _verify_pan_sandbox(pan: str, full_name: str) -> dict:
    """
    TODO: Replace with real Sandbox.co.in PAN API call.
    
    import httpx
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            "https://api.sandbox.co.in/kyc/pan/verify",
            headers={"Authorization": KYC_API_KEY, "x-api-version": "1.0"},
            json={"@entity": "in.co.sandbox.kyc.pan_verification.request", "pan_number": pan}
        )
        data = resp.json()
        valid = data.get("data", {}).get("status") == "VALID"
        return {"valid": valid, "name_match": None, "status": "verified" if valid else "not_found", "message": ""}
    """
    return {
        "valid": True,
        "name_match": None,
        "status": "pending_verification",
        "message": "Sandbox stub — configure KYC_API_KEY and uncomment real call.",
    }
