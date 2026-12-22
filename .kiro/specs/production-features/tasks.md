# Production Features Implementation — Task Breakdown

**Epic**: Transform BidBengaluru into production-ready bank auction platform  
**Estimated Duration**: 20–25 tasks  
**Dependencies**: requirements.md ✅ | design.md ✅

---

## Phase 1: Database Migrations & Schema Updates (5 tasks)

- [ ] **1.1** Create `token_blacklist` table with indexes on `jti` and `mobile`
- [ ] **1.2** Create `emd_payments` table with FK constraints and unique index on `(listing_id, mobile)`
- [ ] **1.3** Create `listing_documents` table with FK to `listings`
- [ ] **1.4** Create `saved_searches` table with JSON `filters` column
- [ ] **1.5** Create `site_visits`, `otp_rate_limits`, `idempotency_cache` tables and add columns `latitude`, `longitude`, `map_url`, `location_locked` to `listings` table

**Acceptance**: All tables created, `SELECT * FROM sqlite_master WHERE type='table'` shows new tables

---

## Phase 2: JWT Authentication & Token Management (4 tasks)

- [ ] **2.1** Install `python-jose[cryptography]` and generate 256-bit `JWT_SECRET_KEY` in `.env`
- [ ] **2.2** Implement `create_access_token()` and `create_refresh_token()` functions in `server/security.py` with 15-min and 7-day expiry
- [ ] **2.3** Update `require_user()` dependency to verify JWT signature and check token blacklist before allowing access
- [ ] **2.4** Create `POST /api/auth/refresh` endpoint that validates refresh token, blacklists old token, issues new access + refresh tokens
- [ ] **2.5** Create `POST /api/auth/logout` endpoint that adds both access and refresh tokens to blacklist

**Acceptance**: Login returns `{access_token, refresh_token}`, protected routes reject expired tokens, logout invalidates tokens

---

## Phase 3: Rate Limiting (OTP & Login) (2 tasks)

- [ ] **3.1** Update `POST /api/auth/otp/send` to check `otp_rate_limits` table: max 3 OTP requests per mobile per 10 minutes, return 429 after limit
- [ ] **3.2** Add IP-based login rate limiting to `POST /api/auth/otp/verify`: max 10 attempts per IP per hour using in-memory dict (or Redis)

**Acceptance**: Send 4 OTPs in 10 min → 429 error, 11 login attempts from same IP → 429 error

---

## Phase 4: EMD Payment Verification & Bid Gating (3 tasks)

- [ ] **4.1** Update `POST /api/payments/order` to accept `purpose='emd'` and `listing_id`, create payment record
- [ ] **4.2** Update `POST /api/payments/webhook` to create `emd_payments` record when EMD payment is confirmed (`status='verified'`)
- [ ] **4.3** Update `POST /api/bids` to query `emd_payments` table and return `402 Payment Required` if no verified EMD found for `(listing_id, mobile)`

**Acceptance**: Bid without EMD → 402 error, pay EMD → bid succeeds

---

## Phase 5: Payment Webhook State Machine (2 tasks)

- [ ] **5.1** Add `PaymentStatus` enum to `server/schemas.py` with states: `created`, `pending`, `paid`, `verified`, `failed`, `refunded`, `forfeited`
- [ ] **5.2** Update `POST /api/payments/webhook` to handle `payment.captured`, `payment.failed`, `refund.processed` events and update `payments` table with idempotency check on `gateway_payment_id`

**Acceptance**: Webhook processes all 3 event types, duplicate events ignored, audit logs created

---

## Phase 6: Location Privacy & Subscription-Gated Map (4 tasks)

- [ ] **6.1** Update `GET /api/listings` and `GET /api/listings/{id}` to mask `exact_address`, `latitude`, `longitude`, `map_url` if `location_locked=1` and user is not subscribed
- [ ] **6.2** Create `POST /api/listings/{id}/unlock-location` endpoint that checks subscription, logs audit event, returns lat/lng
- [ ] **6.3** Update frontend listing detail modal to show **Leaflet map**:
  - Free user: Blurred 1km circle centered on approximate zone
  - Subscribed user: Exact red marker at `latitude, longitude` with popup showing address + Google Maps link
- [ ] **6.4** Add admin pin tool in `src/admin.html`: parse Google Maps URL/coords, draggable Leaflet map, save `latitude`, `longitude` to listing

**Acceptance**: Free user sees blurred circle, subscribed user sees exact pin + download link, admin can drag pin to set location

---

## Phase 7: Document Vault (3 tasks)

- [ ] **7.1** Create `POST /api/admin/listings/{id}/documents` endpoint to upload PDF files, save to `uploads/documents/{listing_id}/`, store metadata in `listing_documents` table
- [ ] **7.2** Create `GET /api/listings/{id}/documents` endpoint to list documents (returns metadata), and `GET /api/listings/{id}/documents/{doc_id}/download` endpoint to serve PDF with subscription check
- [ ] **7.3** Add "Documents" tab in listing detail modal showing document list with download buttons (locked for free users)

**Acceptance**: Admin uploads SARFAESI notice → free user sees locked icon → subscribed user downloads PDF → audit log created

---

## Phase 8: Saved-Search Alerts (2 tasks)

- [ ] **8.1** Create `POST /api/saved-searches` endpoint to save user's current filters as JSON, store in `saved_searches` table
- [ ] **8.2** Add background worker function `check_saved_searches()` that runs every 5 minutes: compare new listings against saved filters, create `notifications` records for matches

**Acceptance**: User saves search → new listing created → notification appears in-app

---

## Phase 9: Site-Visit Booking (2 tasks)

- [ ] **9.1** Add "Book Site Visit" button in listing modal that opens calendar picker (next 30 days), create `POST /api/site-visits` endpoint to store request in `site_visits` table
- [ ] **9.2** Add "Site Visits" admin page showing pending requests with Confirm/Cancel buttons, send notification to user on confirmation

**Acceptance**: User books visit → admin sees request → confirms → user receives notification

---

## Phase 10: CSV Export (1 task)

- [ ] **10.1** Create `GET /api/admin/export/bids`, `GET /api/admin/export/enquiries`, `GET /api/admin/export/payments`, `GET /api/admin/export/audit-logs` endpoints that return CSV format with proper headers, masked mobile numbers, audit log entry on download

**Acceptance**: Admin clicks "Export CSV" → file downloads as `bidbengaluru_bids_2025-01-25.csv` → audit log created

---

## Phase 11: Audit Logging Enhancements (1 task)

- [ ] **11.1** Add audit log calls to all missing actions: `kyc_approved`, `kyc_rejected`, `subscription_activated`, `exact_location_unlocked`, `document_downloaded`, `listing_updated`, `listing_deleted`, `emd_paid`, `emd_refunded`

**Acceptance**: All critical actions logged, admin can filter logs by action type

---

## Phase 12: Frontend Token Auto-Refresh & Logout (2 tasks)

- [ ] **12.1** Update `src/js/api.js` to intercept 401 responses, call `POST /api/auth/refresh`, retry request with new token, logout if refresh fails
- [ ] **12.2** Add "Logout" button in header that calls `POST /api/auth/logout`, clears `localStorage`, redirects to home

**Acceptance**: Token expires → auto-refreshes → request succeeds, logout button clears session

---

## Phase 13: Idempotency & Health Checks (2 tasks)

- [ ] **13.1** Add `Idempotency-Key` header support to `POST /api/bids` and `POST /api/payments/order`: check `idempotency_cache` table, return cached response if key exists (24-hour TTL)
- [ ] **13.2** Create `GET /health` and `GET /ready` endpoints: return `{"status": "ok", "db": "connected"}` if services healthy, `503` if down

**Acceptance**: Duplicate bid with same idempotency key → returns cached response, `/health` returns 200

---

## Phase 14: OpenStreetMap Tile 403 Fix (1 task)

- [ ] **14.1** Update all Leaflet map initializations to include User-Agent header compliance: add attribution `© OpenStreetMap contributors`, optionally switch to Mapbox tiles (requires API key)

**Acceptance**: Map tiles load without 403 errors in Subscription Map tab

---

## Phase 15: Bilingual Labels (EN + KN) (1 task)

- [ ] **15.1** Add Kannada translations for critical strings: corridor names, bid warnings, subscription prompts, store in `TRANSLATIONS` constant in `src/js/app.js`, toggle via `lang` query param

**Acceptance**: URL with `?lang=kn` shows Kannada labels for zone names and bid warnings

---

## Phase 16: Integration Testing & Bug Fixes (1 task)

- [ ] **16.1** Run full smoke test suite covering all 70 acceptance criteria, fix any bugs found, test on Chrome + Firefox

**Acceptance**: All manual tests pass, zero console errors

---

## Phase 17: Deployment Preparation (1 task)

- [ ] **17.1** Create deployment checklist: generate `JWT_SECRET_KEY`, configure Razorpay webhook URL, create `uploads/documents/` directory, run all DB migrations, update `.env.example`

**Acceptance**: Fresh deployment from ZIP works without manual DB setup

---

## Final Deliverable

- Working production-ready codebase with all 10 features
- Updated `README.md` with deployment instructions
- All DB migrations SQL scripts in `scripts/migrations/`
- Smoke test checklist in `docs/TESTING.md`
- ZIP file ready for deployment

---

## Task Execution Order

Execute tasks sequentially by phase. Each phase's tasks can be parallelized within the phase, but phases must be completed in order due to dependencies.

**Critical path**: Phase 2 (JWT) → Phase 4 (EMD) → Phase 6 (Location Privacy) → Phase 7 (Documents)

**Estimated time**: 2–3 hours for all phases with testing
