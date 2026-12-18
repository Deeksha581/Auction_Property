import sqlite3
from contextlib import contextmanager
from server.config import settings


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.DATABASE_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def get_conn():
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with get_conn() as conn:

        # ── 1. Users ──────────────────────────────────────────────────────────
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mobile TEXT UNIQUE NOT NULL,
                full_name TEXT DEFAULT '',
                email TEXT DEFAULT '',
                role TEXT DEFAULT 'buyer',
                ban_reason TEXT DEFAULT '',
                otp_hash TEXT,
                otp_expires_at TEXT,
                otp_verified INTEGER DEFAULT 0,
                pan_number TEXT,
                face_photo_path TEXT,
                kyc_status TEXT DEFAULT 'not_started',
                kyc_submitted_at TEXT,
                kyc_verified_at TEXT,
                kyc_rejection_reason TEXT DEFAULT '',
                legal_check_status TEXT DEFAULT 'not_started',
                legal_check_summary TEXT DEFAULT '',
                active_plan TEXT DEFAULT 'free',
                plan_expires_at TEXT,
                preferred_lang TEXT DEFAULT 'en',
                created_at TEXT NOT NULL
            )
            """
        )

        # ── 2. Listings ───────────────────────────────────────────────────────
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS listings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                notice_code TEXT UNIQUE NOT NULL,
                bank_name TEXT NOT NULL,
                authorized_officer TEXT DEFAULT '',
                title TEXT NOT NULL,
                zone TEXT NOT NULL,
                public_area TEXT NOT NULL,
                exact_address TEXT NOT NULL,
                latitude REAL,
                longitude REAL,
                pincode TEXT DEFAULT '',
                move_type TEXT NOT NULL,
                asset_group TEXT NOT NULL,
                item_kind TEXT NOT NULL,
                power_type TEXT DEFAULT 'na',
                fuel_type TEXT DEFAULT 'na',
                specs_summary TEXT NOT NULL,
                possession_type TEXT DEFAULT 'Physical',
                encumbrance_notes TEXT DEFAULT '',
                tax_dues_status TEXT DEFAULT '',
                eauction_provider TEXT DEFAULT '',
                base_price INTEGER NOT NULL,
                emd_amount INTEGER NOT NULL,
                min_increment INTEGER NOT NULL,
                highest_bid INTEGER NOT NULL,
                apply_by TEXT NOT NULL,
                auction_date TEXT NOT NULL,
                closing_at TEXT,
                status TEXT DEFAULT 'Live Bidding',
                img1 TEXT DEFAULT '',
                img2 TEXT DEFAULT '',
                video TEXT DEFAULT '',
                zone_key TEXT DEFAULT '',
                synced_from TEXT DEFAULT '',
                sold_at TEXT,
                reminder_sent INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            )
            """
        )

        # ── 3. Documents ──────────────────────────────────────────────────────
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                listing_id INTEGER NOT NULL,
                doc_type TEXT NOT NULL,
                title TEXT NOT NULL,
                file_path TEXT NOT NULL,
                verified_by_team INTEGER DEFAULT 0,
                uploaded_at TEXT NOT NULL,
                FOREIGN KEY (listing_id) REFERENCES listings(id) ON DELETE CASCADE
            )
            """
        )

        # ── 4. Bids & Proxy Bids ──────────────────────────────────────────────
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS bids (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                listing_id INTEGER NOT NULL,
                bidder_mobile TEXT NOT NULL,
                amount INTEGER NOT NULL,
                is_proxy INTEGER DEFAULT 0,
                dispute_flagged INTEGER DEFAULT 0,
                dispute_reason TEXT DEFAULT '',
                ip_address TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (listing_id) REFERENCES listings(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS proxy_bids (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                listing_id INTEGER NOT NULL,
                bidder_mobile TEXT NOT NULL,
                max_amount INTEGER NOT NULL,
                active INTEGER DEFAULT 1,
                created_at TEXT NOT NULL,
                UNIQUE(listing_id, bidder_mobile)
            )
            """
        )

        # ── 5. Watchlist & Saved Searches ─────────────────────────────────────
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS watchlist (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mobile TEXT NOT NULL,
                listing_id INTEGER NOT NULL,
                UNIQUE(mobile, listing_id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS saved_searches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mobile TEXT NOT NULL,
                label TEXT NOT NULL,
                filter_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )

        # ── 6. Enquiries & Visits ─────────────────────────────────────────────
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS enquiries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                listing_id INTEGER,
                buyer_name TEXT NOT NULL,
                buyer_phone TEXT NOT NULL,
                buyer_email TEXT DEFAULT '',
                lead_source TEXT DEFAULT 'Direct Website',
                assigned_to TEXT DEFAULT '',
                needs_loan INTEGER DEFAULT 0,
                partner_code TEXT DEFAULT '',
                next_follow_up TEXT DEFAULT '',
                note TEXT DEFAULT '',
                follow_up_status TEXT DEFAULT 'New',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS visits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                listing_id INTEGER NOT NULL,
                mobile TEXT NOT NULL,
                preferred_date TEXT NOT NULL,
                status TEXT DEFAULT 'Requested',
                field_notes TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )

        # ── 7. Payments ───────────────────────────────────────────────────────
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT UNIQUE NOT NULL,
                gateway_payment_id TEXT DEFAULT '',
                mobile TEXT NOT NULL,
                purpose TEXT NOT NULL,
                plan_key TEXT DEFAULT '',
                listing_id INTEGER,
                amount_inr INTEGER NOT NULL,
                method TEXT NOT NULL,
                status TEXT NOT NULL,
                receipt_path TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )

        # ── 8. Consents ───────────────────────────────────────────────────────
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS consents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mobile TEXT NOT NULL,
                policy_type TEXT NOT NULL,
                policy_version TEXT NOT NULL,
                ip_address TEXT DEFAULT '',
                accepted_at TEXT NOT NULL
            )
            """
        )

        # ── 9. Notifications ──────────────────────────────────────────────────
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mobile TEXT NOT NULL,
                ntype TEXT NOT NULL,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                read_at TEXT,
                created_at TEXT NOT NULL
            )
            """
        )

        # ── 10. Audit Logs ────────────────────────────────────────────────────
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_mobile TEXT DEFAULT 'system',
                action TEXT NOT NULL,
                entity_type TEXT NOT NULL,
                entity_id TEXT DEFAULT '',
                details TEXT DEFAULT '',
                ip_address TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )

        # ── Indexes ───────────────────────────────────────────────────────────
        conn.execute("CREATE INDEX IF NOT EXISTS idx_listings_zone ON listings(zone);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_listings_taxonomy ON listings(move_type, asset_group, item_kind);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_listings_status ON listings(status);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_bids_listing ON bids(listing_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_enquiries_status ON enquiries(follow_up_status);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_notifications_mobile ON notifications(mobile);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_users_kyc ON users(kyc_status);")

        # ── Safe schema migrations (ADD COLUMN is idempotent) ─────────────────
        _safe_add_column(conn, "users", "ban_reason", "TEXT DEFAULT ''")
        _safe_add_column(conn, "users", "kyc_submitted_at", "TEXT")
        _safe_add_column(conn, "users", "kyc_rejection_reason", "TEXT DEFAULT ''")
        _safe_add_column(conn, "users", "legal_check_status", "TEXT DEFAULT 'not_started'")
        _safe_add_column(conn, "users", "legal_check_summary", "TEXT DEFAULT ''")
        _safe_add_column(conn, "bids", "dispute_reason", "TEXT DEFAULT ''")
        _safe_add_column(conn, "payments", "listing_id", "INTEGER")
        # Zone & foreclosure sync columns
        _safe_add_column(conn, "listings", "zone_key", "TEXT DEFAULT ''")
        _safe_add_column(conn, "listings", "synced_from", "TEXT DEFAULT ''")
        _safe_add_column(conn, "listings", "sold_at", "TEXT")
        _safe_add_column(conn, "listings", "reminder_sent", "INTEGER DEFAULT 0")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_listings_zone_key ON listings(zone_key);")


def _safe_add_column(conn, table: str, column: str, col_def: str):
    """Add a column if it doesn't already exist — safe to call on every startup."""
    try:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")
    except Exception:
        pass  # Column already exists
