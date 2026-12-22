-- Production Features Migration
-- Run this after the initial schema is set up

-- 1. Token blacklist for JWT logout/revocation
CREATE TABLE IF NOT EXISTS token_blacklist (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  jti TEXT UNIQUE NOT NULL,
  mobile TEXT NOT NULL,
  token_type TEXT NOT NULL,  -- access | refresh
  reason TEXT NOT NULL,       -- logout | revoked_by_admin | expired
  revoked_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_token_blacklist_jti ON token_blacklist(jti);
CREATE INDEX IF NOT EXISTS idx_token_blacklist_mobile ON token_blacklist(mobile);

-- 2. EMD (Earnest Money Deposit) payments tracking
CREATE TABLE IF NOT EXISTS emd_payments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  listing_id INTEGER NOT NULL,
  mobile TEXT NOT NULL,
  payment_id INTEGER NOT NULL,
  amount INTEGER NOT NULL,
  status TEXT DEFAULT 'verified',  -- verified | refunded | forfeited
  verified_at TEXT,
  refunded_at TEXT,
  forfeited_at TEXT,
  created_at TEXT NOT NULL,
  FOREIGN KEY (listing_id) REFERENCES listings(id),
  FOREIGN KEY (payment_id) REFERENCES payments(id),
  UNIQUE(listing_id, mobile)
);
CREATE INDEX IF NOT EXISTS idx_emd_payments_listing ON emd_payments(listing_id);
CREATE INDEX IF NOT EXISTS idx_emd_payments_mobile ON emd_payments(mobile);

-- 3. Document vault (SARFAESI notices, RC, encumbrance)
CREATE TABLE IF NOT EXISTS listing_documents (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  listing_id INTEGER NOT NULL,
  doc_type TEXT NOT NULL,  -- sarfaesi_notice | encumbrance | title_deed | rc | tax_receipt | other
  file_name TEXT NOT NULL,
  file_path TEXT NOT NULL,
  file_size INTEGER,
  uploaded_by TEXT,
  uploaded_at TEXT NOT NULL,
  FOREIGN KEY (listing_id) REFERENCES listings(id)
);
CREATE INDEX IF NOT EXISTS idx_listing_documents_listing ON listing_documents(listing_id);

-- 4. Saved searches for alerts
CREATE TABLE IF NOT EXISTS saved_searches (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  mobile TEXT NOT NULL,
  name TEXT,
  filters TEXT NOT NULL,  -- JSON: {"zone_key": "ZONE1", "max_price": 5000000}
  alert_enabled INTEGER DEFAULT 1,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_saved_searches_mobile ON saved_searches(mobile);

-- 5. Site visit booking
CREATE TABLE IF NOT EXISTS site_visits (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  listing_id INTEGER NOT NULL,
  mobile TEXT NOT NULL,
  preferred_date TEXT NOT NULL,
  time_slot TEXT NOT NULL,  -- 10AM | 2PM | 4PM
  status TEXT DEFAULT 'pending',  -- pending | confirmed | cancelled
  confirmed_at TEXT,
  admin_notes TEXT,
  created_at TEXT NOT NULL,
  FOREIGN KEY (listing_id) REFERENCES listings(id)
);
CREATE INDEX IF NOT EXISTS idx_site_visits_listing ON site_visits(listing_id);
CREATE INDEX IF NOT EXISTS idx_site_visits_mobile ON site_visits(mobile);

-- 6. OTP rate limiting
CREATE TABLE IF NOT EXISTS otp_rate_limits (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  mobile TEXT UNIQUE NOT NULL,
  attempts INTEGER DEFAULT 0,
  window_start TEXT NOT NULL,
  locked_until TEXT
);

-- 7. Idempotency cache (prevent double-bid/double-payment)
CREATE TABLE IF NOT EXISTS idempotency_cache (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  key TEXT UNIQUE NOT NULL,
  response TEXT NOT NULL,  -- JSON response
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_idempotency_key ON idempotency_cache(key);

-- 8. Add location fields to listings table
ALTER TABLE listings ADD COLUMN latitude REAL;
ALTER TABLE listings ADD COLUMN longitude REAL;
ALTER TABLE listings ADD COLUMN map_url TEXT;
ALTER TABLE listings ADD COLUMN location_locked INTEGER DEFAULT 1;

-- 9. Update listings to have location_locked = 1 by default for existing rows
UPDATE listings SET location_locked = 1 WHERE location_locked IS NULL;
