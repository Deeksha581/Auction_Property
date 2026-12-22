import requests

BASE_URL = "http://127.0.0.1:8000"

print("=== Testing EMD Payment Verification ===")

# 1. Login
print("1. Logging in...")
otp_resp = requests.post(f"{BASE_URL}/api/auth/send-otp", json={"mobile": "7777666655"})
otp_code = otp_resp.json().get("demo_otp")
verify_resp = requests.post(f"{BASE_URL}/api/auth/verify-otp", json={
    "mobile": "7777666655",
    "otp_code": otp_code
})
access_token = verify_resp.json()["access_token"]
headers = {"Authorization": f"Bearer {access_token}"}
print("OK: Logged in as 7777666655")

# 2. Try to bid without EMD
print("2. Trying to bid without EMD (should fail with 402)...")
bid_resp = requests.post(f"{BASE_URL}/api/bids", headers=headers, json={
    "listing_id": 1,
    "amount": 1000000
})
print(f"Status: {bid_resp.status_code}")
if bid_resp.status_code == 402:
    print(f"OK Blocked: {bid_resp.json()['detail']}")
elif bid_resp.status_code == 403:
    print(f"WARNING: Blocked by subscription (need to upgrade first)")
else:
    print(f"FAILED: Bid allowed without EMD")

# 3. Pay EMD
print("3. Paying EMD for listing #1...")
emd_payment_resp = requests.post(f"{BASE_URL}/api/payments/order", headers=headers, json={
    "mobile": "7777666655",
    "purpose": "emd",
    "listing_id": 1,
    "amount_inr": 50000,
    "method": "razorpay",
    "plan_key": None
})
print(f"Status: {emd_payment_resp.status_code}")
if emd_payment_resp.status_code == 200:
    order_data = emd_payment_resp.json()
    print(f"OK: EMD payment created: {order_data['order_id']}")
    print(f"OK: Status: {order_data['status']}")
    
    # In demo mode, payment is auto-verified
    if order_data.get("demo_mode"):
        print("OK: Demo mode - EMD auto-verified")
        
        # 4. Try to bid again
        print("4. Trying to bid after EMD payment...")
        bid_resp2 = requests.post(f"{BASE_URL}/api/bids", headers=headers, json={
            "listing_id": 1,
            "amount": 1000000
        })
        print(f"Status: {bid_resp2.status_code}")
        if bid_resp2.status_code == 403:
            print(f"WARNING: Subscription required: {bid_resp2.json()['detail']}")
            print("(EMD check passed, but user needs subscription to bid)")
        elif bid_resp2.status_code == 200:
            print("OK: Bid placed successfully!")
        elif bid_resp2.status_code == 402:
            print(f"FAILED: EMD check failed: {bid_resp2.json()['detail']}")
        else:
            print(f"Response: {bid_resp2.json()}")
else:
    print(f"FAILED: EMD payment failed: {emd_payment_resp.text}")

print("=== EMD Test Complete ===")
