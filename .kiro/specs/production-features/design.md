# Production-Grade Real-World Features — Design Document

**Feature**: Transform BidBengaluru into a secure, audit-ready, production bank auction platform  
**Status**: Design Phase  
**Last Updated**: 2025-01-25

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                         Frontend (Vanilla JS)                    │
│  - Leaflet map (free: blur circle | subscribed: exact pin)     │
│  - JWT auto-refresh on 401                                      │
│  - Document vault viewer (locked/unlocked)                      │
│  - Site visit calendar picker                                   │
│  - Saved-search builder                                         │
└─────────────────────────────────────────────────────────────────┘
                              ↓ HTTPS (JWT Bearer)
┌─────────────────────────────────────────────────────────────────┐
│                      FastAPI Backend                             │
│  - JWT middleware (verify + blacklist check)                    │
│  - Rate limiting (OTP: 3/10min, Login: 10/hour/IP)             │
│  - EMD verification gate before bidding                         │
│  - Payment webhook state machine                                │
│  - Audit logger (every critical action)                         │
│  - CSV export endpoints                                         │
└─────────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────────┐
│                      SQLite Database                             │
│  Tables:                                                        │
│  - token_blacklist (jti, revoked_at, reason)                   │
│  - emd_payments (listing_id, mobile, status, verified_at)      │
│  - listing_documents (listing_id, doc_type, file_path)         │
│  - saved_searches (mobile, filters JSON, alert_enabled)        │
│  - site_visits (listing_id, mobile, preferred_date, status)    │
│  - otp_rate_limits (mobile, attempts, window_start)            │
│  - audit_logs (enhanced with more action types)                │
│  - idempotency_cache (key, response, expires_at)               │
└─────────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────────┐
│                    External Services                             │
│  - Razorpay (webhooks → payment state machine)                  │
│  - OpenStreetMap tiles (with User-Agent compliance)             │
│  - Email provider (SendGrid/SMTP for alerts — optional)         │
└─────────────────────────────────────────────────────────────────┘
```

---

## 1. Location Privacy & Subscription-Gated Map

### 1.1 Database Schema Changes

**Update `listings` table:**
```sql
ALTER TABLE listings ADD COLUMN latitude REAL;
ALTER TABLE listings ADD COLUMN longitude REAL;
ALTER TABLE listings ADD COLUMN map_url TEXT;
ALTER TABLE listings ADD COLUMN location_locked INTEGER DEFAULT 1;
```

**Add audit event when user unlocks location:**
```sql
INSERT INTO audit_logs (actor_mobile, action, entity_type, entity_id, details, ip_address, created_at)
VALUES (?, 'exact_location_unlocked', 'listing', ?, ?, ?, ?);
```

### 1.2 Backend Logic

**`GET /api/listings` and `GET /api/listings/{id}`:**
```python
def mask_location(listing, user):
    """Hide exact address if user is not subscribed."""
    if listing["location_locked"] and not user_has_subscription(user):
        listing["exact_address"] = ""
        listing["latitude"] = None
        listing["longitude"] = None
        listing["map_url"] = ""
    return listing
```

**`POST /api/listings/{id}/unlock-location`:**
- Check user subscription status
- If subscribed, log audit event and return lat/lng
- If not subscribed, return 402 Payment Required

### 1.3 Frontend Implementation

**Free user map (blurred circle):**
```javascript
// In listing detail modal
if (listing.location_locked && !isSubscribed) {
  const map = L.map('map-container').setView([approxLat, approxLng], 12);
  L.circle([approxLat, approxLng], {
    radius: 1000,  // 1 km radius
    color: '#f0c040',
    fillColor: '#f0c040',
    fillOpacity: 0.3
  }).addTo(map).bindPopup('Approximate area — Subscribe to see exact location');
}
```

**Subscribed user map (exact pin):**
```javascript
if (!listing.location_locked || isSubscribed) {
  const map = L.map('map-container').setView([listing.latitude, listing.longitude], 16);
  const marker = L.marker([listing.latitude, listing.longitude]).addTo(map);
  marker.bindPopup(`
    <strong>${listing.title}</strong><br>
    ${listing.exact_address}<br>
    <a href="https://www.google.com/maps?q=${listing.latitude},${listing.longitude}" target="_blank">
      Open in Google Maps →
    </a>
  `);
  // Log unlock event
  api.post(`/api/listings/${listing.id}/unlock-location`);
}
```

### 1.4 Admin Pin Tool

**Add to `src/admin.html` listing form:**
```html
<div class="form-group">
  <label>Google Maps URL or Coordinates</label>
  <input type="text" id="map-input" placeholder="Paste Google Maps link or lat,lng">
  <button onclick="parseMapUrl()">Parse Location</button>
  <div id="admin-map" style="height:300px;"></div>
  <input type="hidden" id="latitude" name="latitude">
  <input type="hidden" id="longitude" name="longitude">
  <button onclick="copyCoordinates()">Copy Coordinates</button>
</div>
```

**JavaScript parser:**
```javascript
function parseMapUrl() {
  const input = document.getElementById('map-input').value;
  let lat, lng;
  
  // Extract from various Google Maps URL formats
  if (input.includes('google.com/maps')) {
    const match = input.match(/@(-?\d+\.\d+),(-?\d+\.\d+)/);
    if (match) [_, lat, lng] = match;
  }
  // Extract from goo.gl or maps.app.goo.gl (requires API expansion or manual paste after redirect)
  else if (input.includes('goo.gl') || input.includes('maps.app.goo.gl')) {
    alert('Please open the short link and paste the full URL here.');
    return;
  }
  // Parse DMS: 12°58'23.4"N 77°35'10.8"E
  else if (input.match(/\d+°\d+'\d+\.\d+"[NS]\s+\d+°\d+'\d+\.\d+"[EW]/)) {
    [lat, lng] = parseDMS(input);
  }
  // Direct lat,lng
  else if (input.match(/-?\d+\.\d+,\s*-?\d+\.\d+/)) {
    [lat, lng] = input.split(',').map(s => parseFloat(s.trim()));
  }
  
  if (lat && lng) {
    document.getElementById('latitude').value = lat;
    document.getElementById('longitude').value = lng;
    renderAdminMap(lat, lng);
  }
}

function renderAdminMap(lat, lng) {
  const map = L.map('admin-map').setView([lat, lng], 16);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png').addTo(map);
  const marker = L.marker([lat, lng], {draggable: true}).addTo(map);
  marker.on('dragend', e => {
    const pos = e.target.getLatLng();
    document.getElementById('latitude').value = pos.lat;
    document.getElementById('longitude').value = pos.lng;
  });
}
```

---

## 2. Real JWT Authentication

### 2.1 Database Schema

**Create `token_blacklist` table:**
```sql
CREATE TABLE IF NOT EXISTS token_blacklist (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  jti TEXT UNIQUE NOT NULL,
  mobile TEXT NOT NULL,
  token_type TEXT NOT NULL,  -- access | refresh
  reason TEXT NOT NULL,       -- logout | revoked_by_admin | expired
  revoked_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
CREATE INDEX idx_token_blacklist_jti ON token_blacklist(jti);
```

### 2.2 JWT Generation

**Install dependency:**
```bash
pip install python-jose[cryptography] passlib
```

**`server/security.py` — new JWT functions:**
```python
from jose import JWTError, jwt
from datetime import datetime, timedelta, timezone
import uuid

SECRET_KEY = settings.JWT_SECRET_KEY  # 256-bit random string in .env
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 15
REFRESH_TOKEN_EXPIRE_DAYS = 7

def create_access_token(mobile: str, role: str, kyc_status: str, active_plan: str) -> str:
    """Generate short-lived access token."""
    exp = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "mobile": mobile,
        "role": role,
        "kyc_status": kyc_status,
        "active_plan": active_plan,
        "exp": exp.timestamp(),
        "iat": datetime.now(timezone.utc).timestamp(),
        "jti": str(uuid.uuid4()),
        "type": "access"
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def create_refresh_token(mobile: str) -> str:
    """Generate long-lived refresh token."""
    exp = datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    payload = {
        "mobile": mobile,
        "exp": exp.timestamp(),
        "iat": datetime.now(timezone.utc).timestamp(),
        "jti": str(uuid.uuid4()),
        "type": "refresh"
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def verify_token(token: str) -> dict:
    """Decode and validate JWT. Raises JWTError if invalid/expired."""
    payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    # Check if token is blacklisted
    with get_conn() as conn:
        blacklisted = conn.execute(
            "SELECT 1 FROM token_blacklist WHERE jti = ?", (payload["jti"],)
        ).fetchone()
        if blacklisted:
            raise JWTError("Token has been revoked")
    return payload
```

### 2.3 Middleware Integration

**Update `require_user` dependency:**
```python
from fastapi import Depends, HTTPException, Header

def require_user(authorization: str = Header(None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing or invalid Authorization header")
    token = authorization.replace("Bearer ", "")
    try:
        payload = verify_token(token)
        if payload["type"] != "access":
            raise HTTPException(401, "Invalid token type")
        # Fetch fresh user data from DB
        with get_conn() as conn:
            user = conn.execute("SELECT * FROM users WHERE mobile = ?", (payload["mobile"],)).fetchone()
            if not user:
                raise HTTPException(401, "User not found")
            return dict(user)
    except JWTError as e:
        raise HTTPException(401, f"Token validation failed: {str(e)}")
```

### 2.4 Refresh Token Endpoint

**`POST /api/auth/refresh`:**
```python
@router.post("/refresh")
def refresh_access_token(refresh_token: str = Body(..., embed=True)):
    try:
        payload = verify_token(refresh_token)
        if payload["type"] != "refresh":
            raise HTTPException(400, "Invalid token type")
        
        mobile = payload["mobile"]
        # Revoke old refresh token
        with get_conn() as conn:
            conn.execute(
                "INSERT INTO token_blacklist (jti, mobile, token_type, reason, revoked_at, expires_at) VALUES (?, ?, 'refresh', 'token_refresh', ?, ?)",
                (payload["jti"], mobile, datetime.now(timezone.utc).isoformat(), datetime.fromtimestamp(payload["exp"], timezone.utc).isoformat())
            )
            user = conn.execute("SELECT * FROM users WHERE mobile = ?", (mobile,)).fetchone()
        
        # Issue new tokens
        new_access = create_access_token(mobile, user["role"], user["kyc_status"], user["active_plan"])
        new_refresh = create_refresh_token(mobile)
        return {"access_token": new_access, "refresh_token": new_refresh, "token_type": "bearer"}
    except JWTError as e:
        raise HTTPException(401, f"Refresh failed: {str(e)}")
```

### 2.5 Logout Endpoint

**`POST /api/auth/logout`:**
```python
@router.post("/logout")
def logout(access_token: str = Body(...), refresh_token: str = Body(...)):
    now = datetime.now(timezone.utc).isoformat()
    tokens = []
    
    for token, token_type in [(access_token, "access"), (refresh_token, "refresh")]:
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
            tokens.append((
                payload["jti"], payload["mobile"], token_type, "user_logout", now,
                datetime.fromtimestamp(payload["exp"], timezone.utc).isoformat()
            ))
        except JWTError:
            pass  # Token already invalid, skip
    
    if tokens:
        with get_conn() as conn:
            conn.executemany(
                "INSERT INTO token_blacklist (jti, mobile, token_type, reason, revoked_at, expires_at) VALUES (?, ?, ?, ?, ?, ?)",
                tokens
            )
    return {"status": "logged_out"}
```

### 2.6 Frontend Token Management

**`src/js/auth.js` — auto-refresh on 401:**
```javascript
let accessToken = localStorage.getItem('bb_token');
let refreshToken = localStorage.getItem('bb_refresh_token');

async function refreshAccessToken() {
  try {
    const res = await fetch('/api/auth/refresh', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({refresh_token: refreshToken})
    });
    if (!res.ok) throw new Error('Refresh failed');
    const data = await res.json();
    accessToken = data.access_token;
    refreshToken = data.refresh_token;
    localStorage.setItem('bb_token', accessToken);
    localStorage.setItem('bb_refresh_token', refreshToken);
    return accessToken;
  } catch (e) {
    // Refresh failed — logout user
    localStorage.clear();
    window.location.href = '/#login';
    throw e;
  }
}

// Intercept all API calls
async function apiCall(url, options = {}) {
  options.headers = options.headers || {};
  options.headers['Authorization'] = `Bearer ${accessToken}`;
  
  let res = await fetch(url, options);
  
  if (res.status === 401) {
    // Try refreshing token
    await refreshAccessToken();
    options.headers['Authorization'] = `Bearer ${accessToken}`;
    res = await fetch(url, options);  // Retry with new token
  }
  
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}
```

**Logout button:**
```javascript
async function logout() {
  await fetch('/api/auth/logout', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      access_token: localStorage.getItem('bb_token'),
      refresh_token: localStorage.getItem('bb_refresh_token')
    })
  });
  localStorage.clear();
  window.location.href = '/';
}
```

---

## 3. Rate Limiting

### 3.1 Database Schema

**Create `otp_rate_limits` table:**
```sql
CREATE TABLE IF NOT EXISTS otp_rate_limits (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  mobile TEXT UNIQUE NOT NULL,
  attempts INTEGER DEFAULT 0,
  window_start TEXT NOT NULL,
  locked_until TEXT
);
```

### 3.2 OTP Rate Limiting

**`POST /api/auth/otp/send` — updated:**
```python
from datetime import datetime, timedelta, timezone

MAX_OTP_ATTEMPTS = 3
RATE_LIMIT_WINDOW = 10  # minutes

@router.post("/otp/send")
def send_otp(payload: OtpSendRequest):
    mobile = payload.mobile
    now = datetime.now(timezone.utc)
    
    with get_conn() as conn:
        rate_limit = conn.execute(
            "SELECT * FROM otp_rate_limits WHERE mobile = ?", (mobile,)
        ).fetchone()
        
        if rate_limit:
            rate_limit = dict(rate_limit)
            window_start = datetime.fromisoformat(rate_limit["window_start"])
            elapsed = (now - window_start).total_seconds() / 60  # minutes
            
            # Reset window if >10 minutes passed
            if elapsed > RATE_LIMIT_WINDOW:
                conn.execute(
                    "UPDATE otp_rate_limits SET attempts = 1, window_start = ? WHERE mobile = ?",
                    (now.isoformat(), mobile)
                )
            elif rate_limit["attempts"] >= MAX_OTP_ATTEMPTS:
                time_left = RATE_LIMIT_WINDOW - elapsed
                raise HTTPException(
                    429,
                    f"Too many OTP requests. Try again in {int(time_left)} minutes."
                )
            else:
                conn.execute(
                    "UPDATE otp_rate_limits SET attempts = attempts + 1 WHERE mobile = ?",
                    (mobile,)
                )
        else:
            conn.execute(
                "INSERT INTO otp_rate_limits (mobile, attempts, window_start) VALUES (?, 1, ?)",
                (mobile, now.isoformat())
            )
        
        # Generate and send OTP (existing logic)
        otp_code = generate_otp()
        # ... send SMS ...
        
    return {"status": "sent", "mobile": mobile}
```

### 3.3 Login Rate Limiting (IP-based)

**Use in-memory dict for simplicity (Redis in production):**
```python
from collections import defaultdict

login_attempts = defaultdict(lambda: {"count": 0, "reset_at": datetime.now(timezone.utc)})

MAX_LOGIN_ATTEMPTS_PER_IP = 10
LOGIN_WINDOW = 60  # minutes

@router.post("/otp/verify")
def verify_otp(payload: OtpVerifyRequest, request: Request):
    ip = request.client.host
    now = datetime.now(timezone.utc)
    
    # Check IP rate limit
    if ip in login_attempts:
        entry = login_attempts[ip]
        elapsed = (now - entry["reset_at"]).total_seconds() / 60
        if elapsed > LOGIN_WINDOW:
            login_attempts[ip] = {"count": 1, "reset_at": now}
        elif entry["count"] >= MAX_LOGIN_ATTEMPTS_PER_IP:
            raise HTTPException(429, "Too many login attempts from this IP. Try again in 1 hour.")
        else:
            login_attempts[ip]["count"] += 1
    else:
        login_attempts[ip] = {"count": 1, "reset_at": now}
    
    # Verify OTP (existing logic)
    # ...
```

---

## 4. EMD Payment Verification

### 4.1 Database Schema

**Create `emd_payments` table:**
```sql
CREATE TABLE IF NOT EXISTS emd_payments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  listing_id INTEGER NOT NULL,
  mobile TEXT NOT NULL,
  payment_id INTEGER NOT NULL,  -- FK to payments table
  amount INTEGER NOT NULL,
  status TEXT DEFAULT 'verified',  -- verified | refunded | forfeited
  verified_at TEXT,
  refunded_at TEXT,
  forfeited_at TEXT,
  created_at TEXT NOT NULL,
  FOREIGN KEY (listing_id) REFERENCES listings(id),
  FOREIGN KEY (payment_id) REFERENCES payments(id),
  UNIQUE(listing_id, mobile)  -- One EMD per user per listing
);
```

### 4.2 EMD Payment Flow

**Add "Pay EMD" button in listing detail modal:**
```javascript
// In renderModal() function
if (listing.status === 'Live Bidding' && !userHasPaidEMD) {
  html += `<button class="btn btn-warning" onclick="payEMD(${listing.id}, ${listing.emd_amount})">
    Pay EMD ₹${fmt(listing.emd_amount)}
  </button>`;
}

async function payEMD(listingId, amount) {
  const order = await api.post('/api/payments/order', {
    mobile: localStorage.getItem('bb_mobile'),
    purpose: 'emd',
    listing_id: listingId,
    amount_inr: amount,
    method: 'razorpay'
  });
  // Open Razorpay checkout (existing flow)
  // On success, EMD record created via webhook
}
```

**Update `POST /api/payments/webhook`:**
```python
# In webhook handler, after marking payment as 'paid'
if payment["purpose"] == "emd":
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO emd_payments (listing_id, mobile, payment_id, amount, status, verified_at, created_at)
            VALUES (?, ?, ?, ?, 'verified', ?, ?)
            """,
            (payment["listing_id"], payment["mobile"], payment["id"], payment["amount_inr"],
             now, now)
        )
```

### 4.3 Bid Gating

**Update `POST /api/bids` to check EMD:**
```python
@router.post("")
def place_bid(payload: BidCreateRequest, request: Request, user=Depends(require_user)):
    # Existing KYC + subscription checks...
    
    # NEW: Check EMD payment
    with get_conn() as conn:
        emd = conn.execute(
            "SELECT * FROM emd_payments WHERE listing_id = ? AND mobile = ? AND status = 'verified'",
            (payload.listing_id, user["mobile"])
        ).fetchone()
        
        if not emd:
            listing = conn.execute("SELECT emd_amount FROM listings WHERE id = ?", (payload.listing_id,)).fetchone()
            raise HTTPException(
                402,
                f"EMD payment of ₹{listing['emd_amount']:,} required before bidding. Click 'Pay EMD' in listing details."
            )
        
        # Proceed with bid placement...
```

---

## 5. Payment Webhook State Machine

### 5.1 Payment States

**Enum in `server/schemas.py`:**
```python
from enum import Enum

class PaymentStatus(str, Enum):
    CREATED = "created"
    PENDING = "pending"
    PAID = "paid"
    VERIFIED = "verified"  # Manual admin verification for bank transfer
    FAILED = "failed"
    REFUNDED = "refunded"
    FORFEITED = "forfeited"  # EMD forfeited (winning bid or penalty)
```

**State transitions:**
```
created → pending → paid → (refunded | forfeited)
                    ↓
                verified (manual)
```

### 5.2 Webhook Implementation

**Update `POST /api/payments/webhook`:**
```python
@router.post("/webhook")
async def razorpay_webhook(request: Request):
    body = await request.body()
    sig = request.headers.get("X-Razorpay-Signature", "")
    
    # Verify signature (existing logic)
    # ...
    
    event = json.loads(body)
    event_type = event.get("event")
    entity = event.get("payload", {}).get("payment", {}).get("entity", {})
    
    order_id = entity.get("order_id")
    payment_id = entity.get("id")
    
    with get_conn() as conn:
        payment = conn.execute("SELECT * FROM payments WHERE order_id = ?", (order_id,)).fetchone()
        if not payment:
            return {"status": "ignored"}
        
        payment = dict(payment)
        
        # Idempotency check
        if payment["gateway_payment_id"] == payment_id and payment["status"] in ["paid", "refunded"]:
            return {"status": "already_processed"}
        
        now = datetime.now(timezone.utc).isoformat()
        
        if event_type == "payment.captured":
            conn.execute(
                "UPDATE payments SET gateway_payment_id = ?, status = 'paid', updated_at = ? WHERE order_id = ?",
                (payment_id, now, order_id)
            )
            # Handle post-payment actions (subscription, EMD, etc.)
            handle_payment_success(payment, conn, now)
            
        elif event_type == "payment.failed":
            conn.execute(
                "UPDATE payments SET status = 'failed', updated_at = ? WHERE order_id = ?",
                (now, order_id)
            )
            
        elif event_type == "refund.processed":
            refund_entity = event.get("payload", {}).get("refund", {}).get("entity", {})
            conn.execute(
                "UPDATE payments SET status = 'refunded', refund_id = ?, updated_at = ? WHERE gateway_payment_id = ?",
                (refund_entity.get("id"), now, refund_entity.get("payment_id"))
            )
            # Update EMD status if applicable
            conn.execute(
                "UPDATE emd_payments SET status = 'refunded', refunded_at = ? WHERE payment_id = (SELECT id FROM payments WHERE gateway_payment_id = ?)",
                (now, refund_entity.get("payment_id"))
            )
        
        # Audit log
        conn.execute(
            "INSERT INTO audit_logs (actor_mobile, action, entity_type, entity_id, details, ip_address, created_at) VALUES (?, ?, 'payment', ?, ?, '', ?)",
            (payment["mobile"], f"payment_{event_type.split('.')[1]}", str(payment["id"]), event_type, now)
        )
    
    return {"status": "processed"}

def handle_payment_success(payment, conn, now):
    if payment["purpose"] == "subscription":
        # Activate subscription (existing logic)
        pass
    elif payment["purpose"] == "emd":
        # Create EMD record (shown above)
        pass
```

---

## 6. Document Vault

### 6.1 Database Schema

**Create `listing_documents` table:**
```sql
CREATE TABLE IF NOT EXISTS listing_documents (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  listing_id INTEGER NOT NULL,
  doc_type TEXT NOT NULL,  -- sarfaesi_notice | encumbrance | title_deed | rc | tax_receipt | other
  file_name TEXT NOT NULL,
  file_path TEXT NOT NULL,
  file_size INTEGER,
  uploaded_by TEXT,  -- admin mobile
  uploaded_at TEXT NOT NULL,
  FOREIGN KEY (listing_id) REFERENCES listings(id)
);
```

### 6.2 Upload Endpoint

**`POST /api/admin/listings/{id}/documents`:**
```python
from fastapi import File, UploadFile
import os

@router.post("/{listing_id}/documents")
async def upload_document(
    listing_id: int,
    doc_type: str = Form(...),
    file: UploadFile = File(...),
    _admin=Depends(require_admin)
):
    # Validate file type
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(400, "Only PDF files allowed")
    
    # Save file
    upload_dir = f"uploads/documents/{listing_id}"
    os.makedirs(upload_dir, exist_ok=True)
    file_path = f"{upload_dir}/{uuid.uuid4().hex}_{file.filename}"
    
    with open(file_path, "wb") as f:
        content = await file.read()
        f.write(content)
    
    # Store metadata
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO listing_documents (listing_id, doc_type, file_name, file_path, file_size, uploaded_by, uploaded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (listing_id, doc_type, file.filename, file_path, len(content), _admin["mobile"], now)
        )
        conn.execute(
            "INSERT INTO audit_logs (actor_mobile, action, entity_type, entity_id, details, created_at) VALUES (?, 'document_uploaded', 'listing', ?, ?, ?)",
            (_admin["mobile"], str(listing_id), f"doc_type={doc_type} file={file.filename}", now)
        )
    
    return {"status": "uploaded", "file_path": file_path}
```

### 6.3 Download Endpoint

**`GET /api/listings/{id}/documents/{doc_id}/download`:**
```python
from fastapi.responses import FileResponse

@router.get("/{listing_id}/documents/{doc_id}/download")
def download_document(listing_id: int, doc_id: int, user=Depends(require_user)):
    # Check subscription
    if not has_permission(user, "document_access"):
        raise HTTPException(403, "Upgrade to Basic Buyer or higher to download documents")
    
    with get_conn() as conn:
        doc = conn.execute(
            "SELECT * FROM listing_documents WHERE id = ? AND listing_id = ?",
            (doc_id, listing_id)
        ).fetchone()
        if not doc:
            raise HTTPException(404, "Document not found")
        
        doc = dict(doc)
        
        # Audit log
        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            "INSERT INTO audit_logs (actor_mobile, action, entity_type, entity_id, details, created_at) VALUES (?, 'document_downloaded', 'listing', ?, ?, ?)",
            (user["mobile"], str(listing_id), f"doc_type={doc['doc_type']} doc_id={doc_id}", now)
        )
    
    return FileResponse(doc["file_path"], filename=doc["file_name"], media_type="application/pdf")
```

### 6.4 Frontend UI

**Add "Documents" tab in listing modal:**
```javascript
// In renderModal()
function renderDocumentsTab(listingId, isSubscribed) {
  const docs = await api.get(`/api/listings/${listingId}/documents`);
  
  if (!docs.length) {
    return '<div class="empty-state"><p>No documents uploaded yet.</p></div>';
  }
  
  return docs.map(doc => `
    <div class="document-row">
      <span class="doc-icon">📄</span>
      <div class="doc-info">
        <strong>${DOC_TYPE_LABELS[doc.doc_type]}</strong>
        <span class="text-muted">${doc.file_name} · ${formatFileSize(doc.file_size)}</span>
      </div>
      ${isSubscribed
        ? `<a href="/api/listings/${listingId}/documents/${doc.id}/download" class="btn btn-sm btn-outline" download>Download</a>`
        : `<span class="chip chip-gold">🔒 Subscribe</span>`
      }
    </div>
  `).join('');
}
```

---

## 7–12: Remaining Features (Abbreviated)

Due to length, I'll provide implementation outlines for remaining features in `tasks.md`.

**Key design decisions:**

7. **Leaflet Map**: Free users see circle, subscribed see pin (covered in section 1)

8. **Saved-Search Alerts**:
   - Frontend: "Save This Search" button stores filter JSON
   - Backend cron: Every 5 min, check new listings against saved searches, create notifications

9. **Audit Logs**: Already covered — log every critical action with actor, entity, details

10. **CSV Export**: Endpoints return CSV headers + rows, frontend triggers download via `<a download>`

11. **Site Visit Booking**: Calendar picker → `site_visits` table → admin approval flow

12. **Idempotency, Health Checks, Bilingual**: 
    - Idempotency: Check `idempotency_cache` table before processing
    - Health: `/health` returns DB + service status
    - Bilingual: Hardcode critical EN/KN strings in constants

---

## Testing Strategy

**Unit tests** (optional but recommended):
- JWT generation/verification
- Rate limiting logic
- EMD verification gate
- Document access control

**Manual smoke tests** (required):
1. Free user: See blurred map, cannot download docs
2. Subscribed user: See exact pin, can download docs
3. Place bid without EMD → 402 error
4. Pay EMD → place bid → success
5. Admin upload doc → user downloads → audit log created
6. Logout → token blacklisted → cannot use old token
7. Refresh token → get new access token
8. Send 4 OTPs in 10 min → 429 rate limit
9. Export CSV → file downloads correctly

---

## Deployment Checklist

- [ ] Generate 256-bit `JWT_SECRET_KEY` and add to `.env`
- [ ] Run all DB migrations (create new tables)
- [ ] Set `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` in `.env`
- [ ] Configure webhook URL in Razorpay dashboard: `https://yourdomain.com/api/payments/webhook`
- [ ] Test Leaflet map tile loading (OpenStreetMap 403 fix)
- [ ] Create `uploads/documents/` directory with write permissions
- [ ] Run smoke tests on staging environment
- [ ] Monitor audit logs for first 48 hours after launch

---

## Success Metrics

- **Security**: Zero unauthorized location unlocks, zero invalid tokens accepted
- **Payments**: 100% webhook processing success rate
- **Audit**: Every bid, payment, KYC action logged
- **Performance**: Map tiles load <2 seconds, CSV exports <5 seconds for 1000 rows
- **UX**: Free users understand subscription prompt, subscribed users see exact pins immediately
