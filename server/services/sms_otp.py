"""
SMS OTP Service
===============
Sends OTP via SMS. Demo mode shows OTP in API response.

HOW TO REPLACE WITH REAL SMS:
  1. MSG91: Set SMS_API_KEY, SMS_SENDER_ID and uncomment _send_msg91()
  2. Fast2SMS: Set SMS_API_KEY and uncomment _send_fast2sms()
  3. Twilio: Set SMS_API_KEY (Account SID), SMS_API_SECRET (Auth Token), SMS_SENDER_ID (Twilio number)
"""

import os

SMS_API_KEY = os.getenv("SMS_API_KEY", "")
SMS_SENDER_ID = os.getenv("SMS_SENDER_ID", "BIDBLR")
SMS_PROVIDER = os.getenv("SMS_PROVIDER", "demo")  # demo | msg91 | fast2sms | twilio


async def send_otp(mobile: str, otp_code: str) -> bool:
    """
    Send OTP SMS to mobile. Returns True if sent successfully.
    In demo mode, the OTP is returned in the API response instead.
    """
    if SMS_API_KEY and SMS_PROVIDER == "msg91":
        return await _send_msg91(mobile, otp_code)
    elif SMS_API_KEY and SMS_PROVIDER == "fast2sms":
        return await _send_fast2sms(mobile, otp_code)
    elif SMS_API_KEY and SMS_PROVIDER == "twilio":
        return await _send_twilio(mobile, otp_code)
    # DEMO: no SMS sent — caller returns demo_otp in response
    return False


async def _send_msg91(mobile: str, otp_code: str) -> bool:
    """
    TODO: MSG91 OTP API.
    import httpx
    async with httpx.AsyncClient() as c:
        r = await c.post("https://api.msg91.com/api/v5/otp",
            params={"template_id": "YOUR_TEMPLATE_ID", "mobile": f"91{mobile}",
                    "authkey": SMS_API_KEY, "otp": otp_code})
        return r.status_code == 200
    """
    return False


async def _send_fast2sms(mobile: str, otp_code: str) -> bool:
    """
    TODO: Fast2SMS API.
    import httpx
    async with httpx.AsyncClient() as c:
        r = await c.post("https://www.fast2sms.com/dev/bulkV2",
            headers={"authorization": SMS_API_KEY},
            json={"route": "otp", "variables_values": otp_code,
                  "numbers": mobile, "flash": 0})
        return r.json().get("return") is True
    """
    return False


async def _send_twilio(mobile: str, otp_code: str) -> bool:
    """
    TODO: Twilio SMS API.
    import httpx, os
    account_sid = SMS_API_KEY
    auth_token = os.getenv("SMS_API_SECRET", "")
    async with httpx.AsyncClient() as c:
        r = await c.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json",
            auth=(account_sid, auth_token),
            data={"From": SMS_SENDER_ID, "To": f"+91{mobile}",
                  "Body": f"Your BidBengaluru OTP is {otp_code}. Valid for 5 minutes."})
        return r.status_code == 201
    """
    return False
