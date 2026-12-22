# BidBengaluru - Production Bank Auction Platform

**Version**: 2.0 (JWT Complete)
**Status**: Phase 1-2 Done (5/27 tasks)

## Quick Start

1. Extract ZIP
2. python -m venv .venv
3. .venv\Scripts\activate
4. pip install -r requirements.txt
5. Create .env with JWT_SECRET_KEY
6. python -m uvicorn server.main:app --reload

Access: http://127.0.0.1:8000

## What's Included

- 109 real listings
- JWT auth (access + refresh tokens)
- Location privacy backend
- OTP login
- KYC with webcam
- Bidding system
- Razorpay payments
- Admin panel

## New in v2.0

### Phase 1: Database
- 7 production tables (token_blacklist, emd_payments, listing_documents, etc.)

### Phase 2: JWT Auth
- Access tokens (15 min)
- Refresh tokens (7 days)
- Token blacklist
- /api/auth/refresh
- /api/auth/logout

## Pending (24 tasks)

- Phase 3: Rate limiting
- Phase 4: EMD payment verification
- Phase 5: Payment webhooks
- Phase 6: Interactive Leaflet maps (HIGH PRIORITY)
- Phases 7-17: Document vault, alerts, CSV export, etc.

See .kiro/specs/production-features/ for full docs.

## Test Account

Mobile: 8660085389 (Pro subscriber)
Admin: X-Admin-Key: bidblr-admin-2026

## Documentation

API Docs: http://127.0.0.1:8000/docs

