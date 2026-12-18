"""
Legal / Court Case Background Check Service
=============================================
Checks whether a person has pending court cases, criminal records, or
litigation that should flag their KYC for admin review.

THREE OPTIONS — select via LEGAL_CHECK_PROVIDER env variable:

OPTION A — Manual Admin Review (default, always safe)
  LEGAL_CHECK_PROVIDER=demo
  Result: status="under_review", admin is notified to verify manually
  No external API needed. Admin sees a queue in /admin.html

OPTION B — eCourts Public Data (auto-query)
  LEGAL_CHECK_PROVIDER=ecourts
  Queries India's eCourts public portal (https://services.ecourts.gov.in)
  HOW TO REPLACE: Uncomment _check_ecourts() below.
  Note: eCourts doesn't have an official public API; this uses HTTP scraping
  of their public search endpoint. May break if they change their portal.

OPTION C — Commercial Background Check API
  LEGAL_CHECK_PROVIDER=authbridge   → AuthBridge (https://authbridge.com)
  LEGAL_CHECK_PROVIDER=springverify → SpringVerify (https://springverify.com)
  Set LEGAL_CHECK_API_KEY and LEGAL_CHECK_API_URL for your chosen provider.
  HOW TO REPLACE: Uncomment the relevant function below and add real endpoints.
"""

import os

LEGAL_CHECK_PROVIDER = os.getenv("LEGAL_CHECK_PROVIDER", "demo")
LEGAL_CHECK_API_KEY = os.getenv("LEGAL_CHECK_API_KEY", "")
LEGAL_CHECK_API_URL = os.getenv("LEGAL_CHECK_API_URL", "")


async def run_legal_check(pan: str, full_name: str, mobile: str) -> dict:
    """
    Run legal/court case check.
    Returns:
      {
        "status": "clear" | "flagged" | "under_review",
        "provider": str,
        "cases_found": int,
        "summary": str,
        "requires_admin_review": bool
      }
    """
    provider = LEGAL_CHECK_PROVIDER.lower()

    if provider == "ecourts" and LEGAL_CHECK_API_KEY:
        return await _check_ecourts(pan, full_name)
    elif provider == "authbridge" and LEGAL_CHECK_API_KEY:
        return await _check_authbridge(pan, full_name)
    elif provider == "springverify" and LEGAL_CHECK_API_KEY:
        return await _check_springverify(pan, full_name)
    else:
        # OPTION A: Default — Under Review, admin notified
        return {
            "status": "under_review",
            "provider": "manual_admin_review",
            "cases_found": 0,
            "summary": (
                "Background verification submitted. Our team will review court records, "
                "SARFAESI litigation history, and identity within 24–48 hours. "
                "You will be notified via SMS once verification is complete."
            ),
            "requires_admin_review": True,
        }


# ── OPTION B: eCourts Stub ────────────────────────────────────────────────────

async def _check_ecourts(pan: str, full_name: str) -> dict:
    """
    TODO: Implement eCourts public portal scraping.

    eCourts public search URL:
      https://services.ecourts.gov.in/ecourtindia_v6/?p=casestatus/index

    The portal requires POST with form data including party name and state.
    Use httpx + BeautifulSoup to parse results.

    REPLACE THIS STUB:
    ------------------
    import httpx
    from bs4 import BeautifulSoup

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            "https://services.ecourts.gov.in/ecourtindia_v6/",
            data={"p": "casestatus/partyNameWiseSearchResult", "party_name": full_name, "state_code": "19"},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=15
        )
        soup = BeautifulSoup(resp.text, "html.parser")
        rows = soup.select("table.result-table tr")
        cases_found = max(0, len(rows) - 1)
        if cases_found > 0:
            return {"status": "flagged", "provider": "ecourts", "cases_found": cases_found,
                    "summary": f"{cases_found} case(s) found on eCourts portal. Admin review required.",
                    "requires_admin_review": True}
        return {"status": "clear", "provider": "ecourts", "cases_found": 0,
                "summary": "No cases found on eCourts portal.", "requires_admin_review": False}
    """
    return {
        "status": "under_review",
        "provider": "ecourts_stub",
        "cases_found": 0,
        "summary": "eCourts check stub — set LEGAL_CHECK_PROVIDER=ecourts and implement _check_ecourts().",
        "requires_admin_review": True,
    }


# ── OPTION C-1: AuthBridge Stub ───────────────────────────────────────────────

async def _check_authbridge(pan: str, full_name: str) -> dict:
    """
    TODO: Implement AuthBridge criminal/court background check.

    AuthBridge API docs: https://authbridge.com/api-documentation
    Endpoint: POST {LEGAL_CHECK_API_URL}/v1/criminal-court-check
    Headers: {"Authorization": "Bearer {LEGAL_CHECK_API_KEY}"}
    Body: {"pan": pan, "name": full_name, "check_type": "criminal_court"}

    REPLACE THIS STUB:
    ------------------
    import httpx

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{LEGAL_CHECK_API_URL}/v1/criminal-court-check",
            headers={"Authorization": f"Bearer {LEGAL_CHECK_API_KEY}", "Content-Type": "application/json"},
            json={"pan": pan, "name": full_name, "check_type": "criminal_court"},
            timeout=20,
        )
        data = resp.json()
        clear = data.get("result", {}).get("status") == "CLEAR"
        cases = data.get("result", {}).get("hits", 0)
        return {
            "status": "clear" if clear else "flagged",
            "provider": "authbridge",
            "cases_found": cases,
            "summary": data.get("result", {}).get("summary", ""),
            "requires_admin_review": not clear,
        }
    """
    return {
        "status": "under_review",
        "provider": "authbridge_stub",
        "cases_found": 0,
        "summary": "AuthBridge stub — set LEGAL_CHECK_API_KEY and LEGAL_CHECK_API_URL, then implement _check_authbridge().",
        "requires_admin_review": True,
    }


# ── OPTION C-2: SpringVerify Stub ────────────────────────────────────────────

async def _check_springverify(pan: str, full_name: str) -> dict:
    """
    TODO: Implement SpringVerify background check.

    SpringVerify API docs: https://docs.springverify.com
    Endpoint: POST https://api.springverify.com/v1/employee/add
    Headers: {"Authorization": "Bearer {LEGAL_CHECK_API_KEY}"}
    Body: {"name": full_name, "pan": pan, "checks": ["court", "criminal"]}

    REPLACE THIS STUB:
    ------------------
    import httpx

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            "https://api.springverify.com/v1/employee/add",
            headers={"Authorization": f"Bearer {LEGAL_CHECK_API_KEY}"},
            json={"name": full_name, "pan": pan, "checks": ["court", "criminal"]},
            timeout=20,
        )
        data = resp.json()
        employee_id = data.get("employee_id")
        # SpringVerify is async — poll /v1/employee/{id}/status for result
        return {
            "status": "under_review",
            "provider": "springverify",
            "cases_found": 0,
            "summary": f"SpringVerify check initiated. Ref: {employee_id}. Result in 24–48h.",
            "requires_admin_review": True,
        }
    """
    return {
        "status": "under_review",
        "provider": "springverify_stub",
        "cases_found": 0,
        "summary": "SpringVerify stub — set LEGAL_CHECK_API_KEY, then implement _check_springverify().",
        "requires_admin_review": True,
    }
