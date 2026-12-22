# Production-Grade Real-World Features — BidBengaluru

**Project**: Bank Auction Portal (SARFAESI/DRT) — Full Production Deployment Ready  
**Goal**: Transform the existing demo/MVP into a secure, audit-ready, real-world bank auction platform with all enterprise features.

---

## 1. Location Privacy & Subscription-Gated Map

### 1.1 Free User Experience
- **AC1.1.1**: Free users see only **approximate area** (e.g., "Vidyaranyapura, Zone 5 — Devanahalli") on listing cards
- **AC1.1.2**: Listing detail modal shows a **blurred circle** (1–2 km radius) on Leaflet map centered on the approximate zone
- **AC1.1.3**: "Exact Address" field shows: `🔒 Subscribe to unlock exact location`
- **AC1.1.4**: Google Maps link is hidden until subscription

### 1.2 Subscribed User Experience
- **AC1.2.1**: After subscribing (Basic Buyer / Pro / Investor), exact address is revealed on listing cards
- **AC1.2.2**: Leaflet map shows **exact pin** (red marker) at the property's lat/lng
- **AC1.2.3**: Clicking the pin opens a popup with:
  - Full address
  - "Open in Google Maps" link (opens `https://www.google.com/maps?q=lat,lng`)
  - Property details summary
- **AC1.2.4**: Map tiles load from OpenStreetMap without 403 errors (fix tile usage policy compliance)
- **AC1.2.5**: Audit log records: `{actor_mobile} unlocked exact location for listing #{id}` when map is first viewed

### 1.3 Admin Pin Tool
- **AC1.3.1**: Admin can paste Google Maps URL (full, shortlink `goo.gl`, or `maps.app.goo.gl`) and it auto-extracts lat/lng
- **AC1.3.2**: Admin can paste DMS coordinates (e.g., `12°58'23.4"N 77°35'10.8"E`) and it converts to decimal
- **AC1.3.3**: Admin sees a mini Leaflet map with draggable pin to visually place the location
- **AC1.3.4**: "Copy Coordinates" button copies `lat,lng` to clipboard
- **AC1.3.5**: Saving updates `latitude`, `longitude`, and `map_url` in the `listings` table

---

## 2. Real JWT Authentication with Logout & Token Rotation

### 2.1 JWT Token Management
- **AC2.1.1**: After OTP verification, server issues:
  - **Access token** (short-lived, 15 minutes) — stored in `localStorage` as `bb_token`
  - **Refresh token** (long-lived, 7 days) — stored in `httpOnly` cookie or separate `localStorage` key
- **AC2.1.2**: Access token payload includes: `{ mobile, role, kyc_status, active_plan, exp, iat, jti }`
- **AC2.1.3**: Server validates JWT signature on every protected route using `python-jose` or `PyJWT`
- **AC2.1.4**: Expired access tokens return `401 Unauthorized` with `{ detail: "Token expired" }`

### 2.2 Refresh Token Flow
- **AC2.2.1**: Client detects `401` → sends refresh token to `POST /api/auth/refresh`
- **AC2.2.2**: Server validates refresh token → issues new access + refresh tokens
- **AC2.2.3**: Old refresh token is **revoked** (added to `token_blacklist` table with `revoked_at` timestamp)
- **AC2.2.4**: If refresh token is expired/invalid, return `401` → client redirects to login

### 2.3 Logout & Revocation
- **AC2.3.1**: `POST /api/auth/logout` accepts access + refresh tokens
- **AC2.3.2**: Both tokens added to `token_blacklist` table with `reason='user_logout'`
- **AC2.3.3**: Client clears `localStorage` and `sessionStorage`
- **AC2.3.4**: Admin can revoke all tokens for a user via `/api/auth/revoke-user/{mobile}` (adds all tokens to blacklist)

### 2.4 Security Enhancements
- **AC2.4.1**: JWT secret key is 256-bit random string stored in `.env` as `JWT_SECRET_KEY`
- **AC2.4.2**: All `/api/*` protected routes check token validity before processing
- **AC2.4.3**: Token blacklist is checked on every request (use Redis in production for speed)
- **AC2.4.4**: `jti` (JWT ID) field ensures uniqueness per token

---

## 3. Rate Limiting on OTP & Login

### 3.1 OTP Sending Limits
- **AC3.1.1**: Max **3 OTP requests per mobile per 10 minutes**
- **AC3.1.2**: After 3 attempts, return `429 Too Many Requests` with message: "Too many OTP requests. Try again in 10 minutes."
- **AC3.1.3**: Limit is tracked in `otp_rate_limits` table: `{ mobile, attempts, window_start }`
- **AC3.1.4**: Window resets after 10 minutes

### 3.2 OTP Verification Limits
- **AC3.2.1**: Max **5 incorrect OTP attempts per mobile per session**
- **AC3.2.2**: After 5 failed verifications, OTP is invalidated and user must request a new one
- **AC3.2.3**: Failed attempts logged in `audit_logs` with `action='otp_failed'`

### 3.3 Login Limits
- **AC3.3.1**: Max **10 login attempts per IP per hour**
- **AC3.3.2**: After 10 attempts, return `429` with message: "Too many login attempts from this IP. Try again in 1 hour."
- **AC3.3.3**: Limit tracked in-memory or Redis (key: `login_rate:{ip}`, TTL: 1 hour)

---

## 4. EMD Payment Verification Before Bidding

### 4.1 EMD Requirement Tracking
- **AC4.1.1**: Each listing has `emd_amount` (Earnest Money Deposit) field
- **AC4.1.2**: To bid, user must have:
  - **KYC verified** (`kyc_status = 'verified'`)
  - **Active subscription** (`active_plan` in `['pro_auction_pass', 'investor_annual']`)
  - **EMD payment verified** for that specific listing

### 4.2 EMD Payment Flow
- **AC4.2.1**: User clicks "Pay EMD" button on listing detail modal
- **AC4.2.2**: Creates payment order with `purpose='emd'`, `listing_id={id}`, `amount_inr={emd_amount}`
- **AC4.2.3**: After Razorpay webhook confirms payment, record is created in `emd_payments` table:
  ```sql
  CREATE TABLE emd_payments (
    id INTEGER PRIMARY KEY,
    listing_id INTEGER NOT NULL,
    mobile TEXT NOT NULL,
    payment_id INTEGER NOT NULL,
    amount INTEGER NOT NULL,
    status TEXT DEFAULT 'verified',  -- verified | refunded | forfeited
    verified_at TEXT,
    refunded_at TEXT,
    created_at TEXT
  );
  ```
- **AC4.2.4**: Bidding button remains disabled until `emd_payments` record exists with `status='verified'`

### 4.3 Bid Gating
- **AC4.3.1**: `POST /api/bids` checks:
  ```python
  emd = conn.execute(
      "SELECT * FROM emd_payments WHERE listing_id=? AND mobile=? AND status='verified'",
      (listing_id, user["mobile"])
  ).fetchone()
  if not emd:
      raise HTTPException(402, "EMD payment required before bidding.")
  ```
- **AC4.3.2**: If EMD not found, return `402 Payment Required` with clear message
- **AC4.3.3**: Winning bidder's EMD is marked `forfeited` and applied toward final payment
- **AC4.3.4**: Losing bidders' EMD is marked `refunded` and refund initiated within 7 days

---

## 5. Payment Webhook State Machine

### 5.1 Payment States
- **AC5.1.1**: All payments go through states: `created → pending → paid → (refunded | forfeited | completed)`
- **AC5.1.2**: Razorpay webhook updates payment status:
  - `payment.captured` → `paid`
  - `payment.failed` → `failed`
  - `refund.processed` → `refunded`

### 5.2 Webhook Security
- **AC5.2.1**: Webhook signature verified using `RAZORPAY_WEBHOOK_SECRET`
- **AC5.2.2**: Invalid signature returns `400 Bad Request`
- **AC5.2.3**: Duplicate webhook events ignored (idempotency check on `gateway_payment_id`)

### 5.3 State Transitions
- **AC5.3.1**: `created`: Order created, waiting for user payment
- **AC5.3.2**: `pending`: Payment initiated, awaiting bank confirmation
- **AC5.3.3**: `paid`: Payment confirmed by Razorpay
- **AC5.3.4**: `verified`: Admin manually verified receipt (for bank transfer/NEFT)
- **AC5.3.5**: `refunded`: Money returned to user
- **AC5.3.6**: `forfeited`: EMD applied toward winning bid or penalty

### 5.4 Admin Actions
- **AC5.4.1**: Admin can manually mark payment as `verified` for offline/bank transfers
- **AC5.4.2**: Admin can initiate refund via Razorpay API (button in Admin → Payments)
- **AC5.4.3**: All state changes logged in `audit_logs`

---

## 6. Document Vault (SARFAESI Notices, RC, Encumbrance)

### 6.1 Document Upload
- **AC6.1.1**: Admin can upload multiple documents per listing:
  - SARFAESI/DRT notice (PDF)
  - Encumbrance certificate (PDF)
  - Title deed / Sale deed (PDF)
  - Vehicle RC / Hypothecation discharge (PDF for vehicles)
  - Tax receipts / Khata certificate (PDF)
- **AC6.1.2**: Files stored in `uploads/documents/{listing_id}/` with unique filenames
- **AC6.1.3**: Metadata stored in `listing_documents` table:
  ```sql
  CREATE TABLE listing_documents (
    id INTEGER PRIMARY KEY,
    listing_id INTEGER NOT NULL,
    doc_type TEXT NOT NULL,  -- sarfaesi_notice | encumbrance | title_deed | rc | tax_receipt
    file_name TEXT NOT NULL,
    file_path TEXT NOT NULL,
    uploaded_by TEXT,
    uploaded_at TEXT
  );
  ```

### 6.2 Document Access Control
- **AC6.2.1**: Free users see document names but cannot download (🔒 locked icon)
- **AC6.2.2**: Subscribed users (Basic Buyer+) can download all documents
- **AC6.2.3**: Download audit log: `{mobile} downloaded {doc_type} for listing #{id}`

### 6.3 Frontend Display
- **AC6.3.1**: Listing detail modal shows "Documents" tab
- **AC6.3.2**: Each document shows:
  - Icon (📄 PDF)
  - Document type label
  - File size
  - Download button (enabled only if subscribed)
- **AC6.3.3**: Admin sees "Upload Document" button in listing edit form

---

## 7. Leaflet Interactive Map (Exact Pin After Subscription)

### 7.1 Map Rendering
- **AC7.1.1**: Free users see Leaflet map with:
  - Approximate zone center
  - 1 km radius circle (semi-transparent)
  - No exact marker
- **AC7.1.2**: Subscribed users see:
  - Exact red marker at `latitude, longitude`
  - Popup with full address + Google Maps link
  - Street-level zoom (level 16)

### 7.2 OpenStreetMap Tile Compliance
- **AC7.2.1**: Use OSM tiles via HTTPS: `https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png`
- **AC7.2.2**: Include attribution: `© OpenStreetMap contributors`
- **AC7.2.3**: Set User-Agent header: `BidBengaluru/1.0` to avoid 403 errors
- **AC7.2.4**: Optionally switch to Mapbox tiles (requires API key) for production

### 7.3 Map Tab in Subscription Section
- **AC7.3.1**: "Subscription [Map]" tab shows grid of all subscribed listings
- **AC7.3.2**: Clicking a listing card opens its location on a large Leaflet map
- **AC7.3.3**: Map supports:
  - Zoom controls
  - Fullscreen button
  - Marker clustering if >50 listings

---

## 8. Saved-Search Alerts

### 8.1 Search Criteria Saving
- **AC8.1.1**: User can save search with filters:
  - Zone / Corridor / Direction / Locality
  - Asset group / Item kind
  - Price range (min–max)
- **AC8.1.2**: Saved in `saved_searches` table:
  ```sql
  CREATE TABLE saved_searches (
    id INTEGER PRIMARY KEY,
    mobile TEXT NOT NULL,
    name TEXT,
    filters TEXT NOT NULL,  -- JSON: {"zone_key": "ZONE1_MG_ROAD", "max_price": 5000000}
    alert_enabled INTEGER DEFAULT 1,
    created_at TEXT
  );
  ```

### 8.2 New Listing Matching
- **AC8.2.1**: When a new listing is created (admin or scraper), check all active saved searches
- **AC8.2.2**: For each match, create notification:
  ```sql
  INSERT INTO notifications (mobile, ntype, title, body, created_at)
  VALUES (?, 'new_listing_match', 'New listing matches your search', ?, ?)
  ```
- **AC8.2.3**: Notification includes:
  - Listing title + zone + price
  - "View Listing" link

### 8.3 Alert Delivery
- **AC8.3.1**: In-app: Red badge on notification bell icon
- **AC8.3.2**: WebSocket: Push notification to connected clients
- **AC8.3.3**: Email: Send summary email (if `EMAIL_ENABLED=true` in `.env`)
- **AC8.3.4**: SMS/WhatsApp: Optional via Twilio/MSG91 (future enhancement)

---

## 9. Comprehensive Audit Logs

### 9.1 Logged Events
- **AC9.1.1**: All critical actions logged with:
  - `actor_mobile`: Who performed the action
  - `action`: Event type (see list below)
  - `entity_type`: What was affected (user, listing, bid, payment)
  - `entity_id`: ID of the affected entity
  - `details`: JSON with extra context
  - `ip_address`: Request IP
  - `created_at`: Timestamp

### 9.2 Action Types to Log
- `kyc_submitted`, `kyc_approved`, `kyc_rejected`
- `subscription_activated`, `subscription_expired`
- `bid_placed`, `bid_disputed`, `proxy_bid_fired`
- `payment_created`, `payment_verified`, `payment_refunded`
- `emd_paid`, `emd_refunded`, `emd_forfeited`
- `listing_created`, `listing_updated`, `listing_deleted`
- `exact_location_unlocked`, `document_downloaded`
- `login`, `logout`, `token_refreshed`, `otp_sent`, `otp_verified`

### 9.3 Admin Audit View
- **AC9.3.1**: Admin panel shows "Audit Logs" page with filterable table
- **AC9.3.2**: Filters: Date range, action type, actor mobile, entity type
- **AC9.3.3**: Export to CSV button

---

## 10. CSV Export (Bids, Enquiries, Payments)

### 10.1 Export Endpoints
- **AC10.1.1**: `GET /api/admin/export/bids?listing_id={id}` → CSV of all bids for a listing
- **AC10.1.2**: `GET /api/admin/export/enquiries?start_date={date}&end_date={date}` → CSV of enquiries in date range
- **AC10.1.3**: `GET /api/admin/export/payments?status={status}` → CSV of payments filtered by status
- **AC10.1.4**: `GET /api/admin/export/audit-logs?action={action}` → CSV of audit logs

### 10.2 CSV Format
- **AC10.2.1**: First row: Column headers
- **AC10.2.2**: Date/time columns in ISO 8601 format
- **AC10.2.3**: Money columns without currency symbol (plain numbers for Excel pivot tables)
- **AC10.2.4**: Mobile numbers masked: `XXXXXX1234`

### 10.3 Download Experience
- **AC10.3.1**: Button labeled "Export to CSV" in Admin → Bids / Enquiries / Payments
- **AC10.3.2**: File downloads with name: `bidbengaluru_{type}_{date}.csv`
- **AC10.3.3**: Logged in audit: `{admin_mobile} exported {type} CSV`

---

## 11. Site-Visit Booking with Calendar

### 11.1 Booking Flow
- **AC11.1.1**: Listing detail modal shows "Book Site Visit" button
- **AC11.1.2**: Opens a date picker (calendar) showing next 30 days
- **AC11.1.3**: User selects preferred date + time slot (10AM / 2PM / 4PM)
- **AC11.1.4**: Submission creates record in `site_visits` table:
  ```sql
  CREATE TABLE site_visits (
    id INTEGER PRIMARY KEY,
    listing_id INTEGER NOT NULL,
    mobile TEXT NOT NULL,
    preferred_date TEXT NOT NULL,
    time_slot TEXT NOT NULL,
    status TEXT DEFAULT 'pending',  -- pending | confirmed | cancelled
    confirmed_at TEXT,
    admin_notes TEXT,
    created_at TEXT
  );
  ```

### 11.2 Admin Review
- **AC11.2.1**: Admin panel shows "Site Visits" page with pending requests
- **AC11.2.2**: Admin can:
  - Confirm visit (sends notification to user)
  - Cancel visit (with reason)
  - Add internal notes
- **AC11.2.3**: Confirmed visits appear in user's "My Activity" page

### 11.3 Notifications
- **AC11.3.1**: After booking, user receives: "Site visit request submitted. We'll confirm within 24 hours."
- **AC11.3.2**: After admin confirms: "Your site visit for {listing_title} is confirmed on {date} at {time}."
- **AC11.3.3**: 1 day before visit: Reminder notification sent

---

## 12. Additional Production Enhancements

### 12.1 Idempotency Keys
- **AC12.1.1**: Bidding and payment endpoints accept `Idempotency-Key` header
- **AC12.1.2**: Duplicate requests with same key return cached response (prevent double-bid/double-pay)
- **AC12.1.3**: Keys stored in `idempotency_cache` table with 24-hour TTL

### 12.2 Health Checks
- **AC12.2.1**: `GET /health` returns `{"status": "ok", "db": "connected"}`
- **AC12.2.2**: `GET /ready` checks:
  - DB connection
  - Redis connection (if used)
  - Returns `200` if all healthy, `503` if any service down

### 12.3 CORS & CSP Headers
- **AC12.3.1**: CORS headers configured for allowed origins (production domain)
- **AC12.3.2**: CSP headers block inline scripts in production

### 12.4 Bilingual Labels (English + Kannada)
- **AC12.4.1**: Critical notices, corridor names, and bid warnings show both EN + KN
- **AC12.4.2**: User can toggle language in profile settings (future: full i18n)

---

## Success Criteria

- All 70 acceptance criteria pass manual testing
- Zero console errors on frontend
- All API endpoints return proper HTTP status codes
- Audit logs capture every critical action
- Location privacy enforced: free users never see exact address
- EMD verification blocks bids without payment
- JWT tokens rotate securely, logout works
- CSV exports work for bids, enquiries, payments
- OpenStreetMap tiles load without 403 errors
- Site-visit booking creates pending requests visible to admin

---

## Out of Scope (Future Enhancements)

- Real-time video streaming for property walkthroughs
- Blockchain-based bid verification
- Multi-language full i18n (only EN + KN critical notices in this phase)
- Mobile app (React Native / Flutter)
- Advanced analytics dashboard (charts, graphs)
