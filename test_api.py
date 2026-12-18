"""Quick end-to-end API smoke test."""
import urllib.request, json, sys

BASE = "http://127.0.0.1:8001"
PASS = 0; FAIL = 0

def check(name, url, method="GET", body=None, headers=None, token=None):
    global PASS, FAIL
    h = {"Content-Type": "application/json"}
    if headers: h.update(headers)
    if token: h["Authorization"] = f"Bearer {token}"
    try:
        data = json.dumps(body).encode() if body else None
        req = urllib.request.Request(url, data=data, headers=h, method=method)
        r = urllib.request.urlopen(req, timeout=5)
        d = json.loads(r.read())
        if isinstance(d, list):
            print(f"  PASS  {name}: {len(d)} items")
        elif isinstance(d, dict):
            keys = list(d.keys())[:4]
            print(f"  PASS  {name}: {keys}")
        PASS += 1
        return d
    except Exception as e:
        print(f"  FAIL  {name}: {e}")
        FAIL += 1
        return None

print("\n=== BidBengaluru API Smoke Test ===\n")

# Basic endpoints
check("Health",    f"{BASE}/health")
check("Stats",     f"{BASE}/api/stats")
check("Listings",  f"{BASE}/api/listings")
check("Listing #1",f"{BASE}/api/listings/1")
check("Bids",      f"{BASE}/api/bids/1")
check("Plans",     f"{BASE}/api/subscriptions/plans")

# Auth flow
res = check("Send OTP", f"{BASE}/api/auth/send-otp", "POST", {"mobile": "9999900001"})
otp = res.get("demo_otp") if res else None
print(f"         demo_otp = {otp}")

token = None
if otp:
    res2 = check("Verify OTP", f"{BASE}/api/auth/verify-otp", "POST",
                 {"mobile": "9999900001", "otp_code": otp})
    token = res2.get("access_token") if res2 else None
    print(f"         token = {token[:30] if token else 'NONE'}...")

# Auth-gated endpoints
if token:
    check("Watchlist",  f"{BASE}/api/watchlist", token=token)
    check("Notifs",     f"{BASE}/api/notifications", token=token)
    check("Pay History",f"{BASE}/api/payments/history", token=token)

# Admin endpoints
check("Admin Analytics", f"{BASE}/api/admin/analytics",
      headers={"x-admin-key": "bidblr-admin-2026"})
check("KYC Queue", f"{BASE}/api/admin/kyc/queue",
      headers={"x-admin-key": "bidblr-admin-2026"})
check("Admin Users", f"{BASE}/api/admin/users",
      headers={"x-admin-key": "bidblr-admin-2026"})
check("Enquiries", f"{BASE}/api/enquiries",
      headers={"x-admin-key": "bidblr-admin-2026"})
check("Visits", f"{BASE}/api/enquiries/visits",
      headers={"x-admin-key": "bidblr-admin-2026"})
check("Audit Logs", f"{BASE}/api/admin/audit-logs",
      headers={"x-admin-key": "bidblr-admin-2026"})

# Frontend pages
try:
    r = urllib.request.urlopen(f"{BASE}/", timeout=5)
    code = r.getcode()
    print(f"  PASS  GET /  → HTTP {code} (buyer portal)")
    PASS += 1
except Exception as e:
    print(f"  FAIL  GET /  → {e}"); FAIL += 1

try:
    r = urllib.request.urlopen(f"{BASE}/admin", timeout=5)
    code = r.getcode()
    print(f"  PASS  GET /admin  → HTTP {code} (admin console)")
    PASS += 1
except Exception as e:
    print(f"  FAIL  GET /admin  → {e}"); FAIL += 1

print(f"\n=== Results: {PASS} passed, {FAIL} failed ===\n")
sys.exit(0 if FAIL == 0 else 1)
