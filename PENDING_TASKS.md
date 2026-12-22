# 🚧 PENDING PRODUCTION TASKS — Implementation Checklist

## ✅ What's Working NOW (After Latest Fix)

1. ✅ **Location Privacy** — Free users see only "Locality, Bengaluru" (exact address hidden)
2. ✅ **5-Zone + N/S/E/W Corridor Filters** — All working
3. ✅ **Database Migration** — All 7 production tables created
4. ✅ **JWT Secret Generated** — Ready for token implementation
5. ✅ **109 Listings** — All locked by default

---

## ❌ REMAINING TASKS (24 tasks across 16 phases)

### **Phase 2: JWT Authentication & Token Management** (4 tasks)
⏳ **Status**: JWT dependencies installed, secret generated  
📝 **What's needed**:

1. Update `server/security.py`:
   - Add `create_refresh_token()` function (7-day expiry)
   - Update `verify_token()` to check `token_blacklist` table
   - Add `jti` (JWT ID) to tokens for unique identification

2. Create `POST /api/auth/refresh` endpoint in `server/routes/auth.py`:
   - Validates refresh token
   - Blacklists old refresh token
   - Issues new access + refresh tokens

3. Create `POST /api/auth/logout` endpoint:
   - Accepts access + refresh tokens
   - Adds both to `token_blacklist`
   - Clears client localStorage

4. Update `POST /api/auth/otp/verify` to return both tokens:
   ```json
   {
     "access_token": "eyJ...",
     "refresh_token": "eyJ...",
     "user": {...}
   }
   ```

📄 **Implementation guide**: `.kiro/specs/production-features/design.md` Section 2

---

### **Phase 3: Rate Limiting** (2 tasks)
⏳ **Status**: `otp_rate_limits` table created  
📝 **What's needed**:

1. Update `POST /api/auth/otp/send` in `server/routes/auth.py`:
   - Check `otp_rate_limits` table
   - Max 3 OTP requests per mobile per 10 minutes
   - Return `429 Too Many Requests` after limit
   - Reset window after 10 minutes

2. Add IP-based login rate limiting:
   - Use in-memory dict: `login_attempts[ip] = {count, reset_at}`
   - Max 10 login attempts per IP per hour
   - Return `429` after limit

📄 **Implementation guide**: `.kiro/specs/production-features/design.md` Section 3

---

### **Phase 4: EMD Payment Verification** (3 tasks)
⏳ **Status**: `emd_payments` table created  
📝 **What's needed**:

1. Update `POST /api/payments/order` in `server/routes/payments.py`:
   - Accept `purpose='emd'` and `listing_id`
   - Create payment record with purpose

2. Update `POST /api/payments/webhook`:
   - When EMD payment confirmed, create record in `emd_payments` table:
     ```sql
     INSERT INTO emd_payments (listing_id, mobile, payment_id, amount, status, verified_at, created_at)
     VALUES (?, ?, ?, ?, 'verified', ?, ?)
     ```

3. Update `POST /api/bids` in `server/routes/bids.py`:
   - Query `emd_payments` table before accepting bid
   - Return `402 Payment Required` if no verified EMD found
   - Add "Pay EMD" button in frontend listing modal

📄 **Implementation guide**: `.kiro/specs/production-features/design.md` Section 4

---

### **Phase 5: Payment Webhook State Machine** (2 tasks)
⏳ **Status**: `payments` table exists  
📝 **What's needed**:

1. Add `PaymentStatus` enum to `server/schemas.py`:
   ```python
   class PaymentStatus(str, Enum):
       CREATED = "created"
       PENDING = "pending"
       PAID = "paid"
       VERIFIED = "verified"
       FAILED = "failed"
       REFUNDED = "refunded"
       FORFEITED = "forfeited"
   ```

2. Update `POST /api/payments/webhook`:
   - Handle `payment.captured` → update status to `paid`
   - Handle `payment.failed` → update status to `failed`
   - Handle `refund.processed` → update status to `refunded`
   - Add idempotency check on `gateway_payment_id`
   - Create audit log for each state change

📄 **Implementation guide**: `.kiro/specs/production-features/design.md` Section 5

---

### **Phase 6: Interactive Map (Free vs Subscribed)** (4 tasks)
⏳ **Status**: Location locking works, but no map display yet  
📝 **What's needed**:

1. Create `POST /api/listings/{id}/unlock-location` endpoint:
   - Check user subscription
   - Create audit log: `exact_location_unlocked`
   - Return `{latitude, longitude, exact_address, map_url}`

2. Add Leaflet map to listing detail modal in `src/js/listings.js`:
   - **Free user**: Show blurred 1km radius circle centered on zone
   - **Subscribed user**: Show exact red marker with popup (address + Google Maps link)
   - Fix OpenStreetMap 403 errors by adding User-Agent header

3. Create Subscription Map tab in `src/index.html`:
   - Grid of all subscribed listings
   - Click listing → opens Leaflet map with exact pin
   - Full-screen map option

4. Add admin pin tool in `src/admin.html` listing form:
   - Parse Google Maps URL to extract lat/lng
   - Draggable Leaflet map for visual pin placement
   - "Copy Coordinates" button
   - Save to `latitude`, `longitude`, `map_url` fields

📄 **Implementation guide**: `.kiro/specs/production-features/design.md` Sections 1 & 7

---

### **Phase 7: Document Vault** (3 tasks)
⏳ **Status**: `listing_documents` table created, `uploads/documents/` folder exists  
📝 **What's needed**:

1. Create `POST /api/admin/listings/{id}/documents` endpoint:
   - Accept PDF file upload
   - Save to `uploads/documents/{listing_id}/`
   - Store metadata in `listing_documents` table
   - Document types: `sarfaesi_notice`, `encumbrance`, `title_deed`, `rc`, `tax_receipt`

2. Create download endpoints:
   - `GET /api/listings/{id}/documents` → List documents
   - `GET /api/listings/{id}/documents/{doc_id}/download` → Serve PDF
   - Check subscription before allowing download
   - Create audit log on download

3. Add "Documents" tab in listing detail modal:
   - Show list of documents with file sizes
   - Download button (enabled only if subscribed)
   - Lock icon for free users

📄 **Implementation guide**: `.kiro/specs/production-features/design.md` Section 6

---

### **Phase 8: Saved-Search Alerts** (2 tasks)
⏳ **Status**: `saved_searches` table created, `notifications` table exists  
📝 **What's needed**:

1. Create `POST /api/saved-searches` endpoint:
   - Save current filters as JSON
   - Store in `saved_searches` table
   - Add "Save This Search" button in frontend

2. Create background worker function:
   - Runs every 5 minutes (add to `server/workers/auction_scheduler.py`)
   - Compare new listings against all active saved searches
   - Create notification for each match
   - Send via WebSocket to connected clients

📄 **Implementation guide**: `.kiro/specs/production-features/design.md` Section 8

---

### **Phase 9: Site-Visit Booking** (2 tasks)
⏳ **Status**: `site_visits` table created  
📝 **What's needed**:

1. Create `POST /api/site-visits` endpoint:
   - Accept `listing_id`, `preferred_date`, `time_slot`
   - Store in `site_visits` table with `status='pending'`
   - Add calendar picker in frontend modal

2. Create admin "Site Visits" page in `src/admin.html`:
   - Show pending requests
   - Confirm/Cancel buttons
   - Send notification to user on confirmation

📄 **Implementation guide**: `.kiro/specs/production-features/design.md` Section 11

---

### **Phase 10: CSV Export** (1 task)
⏳ **Status**: All data exists in database  
📝 **What's needed**:

Create 4 export endpoints in `server/routes/admin.py`:
- `GET /api/admin/export/bids?listing_id={id}`
- `GET /api/admin/export/enquiries?start_date={date}&end_date={date}`
- `GET /api/admin/export/payments?status={status}`
- `GET /api/admin/export/audit-logs?action={action}`

Return CSV format with:
- Proper headers
- Masked mobile numbers (`XXXXXX1234`)
- ISO 8601 dates
- Create audit log on export

📄 **Implementation guide**: `.kiro/specs/production-features/design.md` Section 10

---

### **Phase 11: Audit Logging Enhancements** (1 task)
⏳ **Status**: `audit_logs` table exists, some actions already logged  
📝 **What's needed**:

Add audit log calls for missing actions:
- `kyc_approved`, `kyc_rejected` (in `server/routes/kyc.py`)
- `subscription_activated` (in `server/routes/payments.py`)
- `exact_location_unlocked` (new endpoint)
- `document_downloaded` (new endpoint)
- `listing_updated`, `listing_deleted` (in `server/routes/admin.py`)
- `emd_paid`, `emd_refunded` (in `server/routes/payments.py`)

Add admin "Audit Logs" page with filters.

📄 **Implementation guide**: `.kiro/specs/production-features/design.md` Section 9

---

### **Phase 12: Frontend Token Auto-Refresh** (2 tasks)
⏳ **Status**: Basic JWT exists, no refresh logic  
📝 **What's needed**:

1. Update `src/js/api.js`:
   - Intercept 401 responses
   - Call `POST /api/auth/refresh` with refresh token
   - Retry original request with new access token
   - Logout if refresh fails

2. Add "Logout" button in `src/index.html` header:
   - Call `POST /api/auth/logout`
   - Clear `localStorage` (access_token, refresh_token, bb_mobile, etc.)
   - Redirect to home

📄 **Implementation guide**: `.kiro/specs/production-features/design.md` Section 2.6

---

### **Phase 13: Idempotency Keys** (2 tasks)
⏳ **Status**: `idempotency_cache` table created  
📝 **What's needed**:

1. Update `POST /api/bids`:
   - Accept `Idempotency-Key` header
   - Check `idempotency_cache` table
   - Return cached response if key exists (24-hour TTL)
   - Prevents double-bid

2. Update `POST /api/payments/order`:
   - Accept `Idempotency-Key` header
   - Check cache before creating order
   - Prevents double-payment

📄 **Implementation guide**: `.kiro/specs/production-features/design.md` Section 12.1

---

### **Phase 14: Health Checks** (1 task)
⏳ **Status**: None  
📝 **What's needed**:

Create 2 endpoints in `server/main.py`:
- `GET /health` → Returns `{"status": "ok", "db": "connected"}`
- `GET /ready` → Checks DB + services, returns `200` if healthy, `503` if down

📄 **Implementation guide**: `.kiro/specs/production-features/design.md` Section 12.2

---

### **Phase 15: OpenStreetMap 403 Fix** (1 task)
⏳ **Status**: Map tiles return 403 errors  
📝 **What's needed**:

Update all Leaflet map initializations in frontend:
- Add User-Agent compliance
- Include attribution: `© OpenStreetMap contributors`
- Optionally switch to Mapbox tiles (requires API key)

📄 **Implementation guide**: `.kiro/specs/production-features/design.md` Section 7.2

---

### **Phase 16: Bilingual Labels (EN + KN)** (1 task)
⏳ **Status**: None  
📝 **What's needed**:

Add Kannada translations for critical strings:
- Corridor names (Zone 1 MG Road = ಜೋನ್ 1 MG ರೋಡ್)
- Bid warnings
- Subscription prompts
- Store in `TRANSLATIONS` constant in `src/js/app.js`
- Toggle via `?lang=kn` query param

📄 **Implementation guide**: `.kiro/specs/production-features/design.md` Section 12.4

---

### **Phase 17: Integration Testing & Bug Fixes** (1 task)
⏳ **Status**: Manual testing required after all features implemented  
📝 **What's needed**:

Run full smoke test suite:
1. Free user: See blurred circle, cannot download docs
2. Subscribed user: See exact pin, can download docs
3. Bid without EMD → 402 error
4. Pay EMD → bid succeeds
5. Logout → token blacklisted
6. Send 4 OTPs in 10min → 429 rate limit
7. Admin upload doc → user downloads → audit log created
8. Export CSV → file downloads correctly

📄 **Testing checklist**: `.kiro/specs/production-features/requirements.md` Section "Success Criteria"

---

## 📊 Summary

**Total Tasks**: 25  
**Completed**: 1 (Phase 1: Database Migrations)  
**Remaining**: 24 tasks across 16 phases

**Estimated Time**: 8–12 hours for all features (1–2 hours per phase)

**Critical Path** (do these first):
1. Phase 2 (JWT) → Phase 4 (EMD) → Phase 6 (Maps) → Phase 7 (Documents)

**Next Step**: Start with Phase 2 (JWT Authentication) — follow `.kiro/specs/production-features/design.md` Section 2 for code examples.

---

## 📁 Reference Files

All specs are in `.kiro/specs/production-features/`:
- `requirements.md` — 70+ acceptance criteria
- `design.md` — Full technical design with code snippets
- `tasks.md` — This checklist with detailed task breakdown

Database: `data/auction.db` (109 listings, all locked)  
Server: http://127.0.0.1:8000  
Admin: http://127.0.0.1:8000/admin (key: `bidblr-admin-2026`)
