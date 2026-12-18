"""
Seed script — populates the DB with realistic Bengaluru auction listings.
Uses the new 5-zone system (ZONE1_MG_ROAD … ZONE5_DEVANAHALLI) and
includes all asset groups including Agricultural Land, Industrial Land,
Land for Lease, and Vacant Land / Fields.

Run: python -m scripts.seed_db
"""
from datetime import datetime, timezone
from server.db import get_conn, init_db


def seed():
    init_db()
    now = datetime.now(timezone.utc).isoformat()

    columns = [
        "notice_code", "bank_name", "authorized_officer", "title",
        "zone", "zone_key", "public_area", "exact_address",
        "latitude", "longitude", "pincode",
        "move_type", "asset_group", "item_kind", "power_type", "fuel_type",
        "specs_summary", "possession_type", "encumbrance_notes", "tax_dues_status",
        "eauction_provider",
        "base_price", "emd_amount", "min_increment", "highest_bid",
        "apply_by", "auction_date", "closing_at", "status",
        "img1", "img2", "video",
        "synced_from", "created_at",
    ]

    listings = [

        # ── Zone 1 — MG Road CBD ─────────────────────────────────────────────
        (
            "BLR-PROP-101", "Canara Bank", "Authorized Officer, Central Branch",
            "G+2 Individual House — Swaghat Layout, Vidyaranyapura",
            "CENTRAL", "ZONE5_DEVANAHALLI",
            "Vidyaranyapura", "Site 14, Swaghat Layout, Vidyaranyapura, Bengaluru – 560097",
            13.0785, 77.5592, "560097",
            "non_moveable", "residential", "individual_house", "na", "na",
            "G+2 House · 1,200 Sq. Ft. · North Facing · Physical Possession · 3 BHK",
            "Physical", "Subject to SARFAESI Sec.13(2) verification", "Verify BBMP tax dues before bidding",
            "e-BKray / Canara Bank Portal",
            16200000, 1620000, 100000, 16200000,
            "31 Dec 2026", "02 Jan 2027", "2027-01-02T10:00:00Z", "Live Bidding",
            "/media/swaghat-1.jpeg", "/media/swaghat-2.jpeg", "/media/swaghat-video.mp4",
            "manual", now,
        ),
        (
            "BLR-PROP-CBD-01", "HDFC Bank", "Recovery Officer, MG Road Branch",
            "Commercial Office Space — Brigade Road, MG Road CBD",
            "CENTRAL", "ZONE1_MG_ROAD",
            "Brigade Road", "No. 42, 2nd Floor, Brigade Road, Bengaluru – 560025",
            12.9716, 77.6069, "560025",
            "non_moveable", "commercial_land", "office_space", "na", "na",
            "Office Space · 1,800 Sq. Ft. · 2nd Floor · Prime CBD Location · Physical Possession",
            "Physical", "Encumbrance clear as per bank records", "Verified BBMP tax clear",
            "HDFC e-Auction",
            28500000, 2850000, 200000, 28500000,
            "15 Jan 2027", "17 Jan 2027", "2027-01-17T11:00:00Z", "Live Bidding",
            "", "", "",
            "manual", now,
        ),

        # ── Zone 2 — Electronic City ─────────────────────────────────────────
        (
            "BLR-PROP-102", "State Bank of India", "Recovery Officer, South Zone",
            "Industrial Land / Shed — Bommasandra Industrial Area",
            "SOUTH", "ZONE2_ELECTRONIC_CITY",
            "Bommasandra", "Survey No. 123, Bommasandra Industrial Area, Bengaluru – 560099",
            12.8183, 77.6963, "560099",
            "non_moveable", "land", "industrial_land", "na", "na",
            "Industrial Land · 10,000 Sq. Ft. · KIADB Allotted · Shed + Office · Physical Possession",
            "Physical", "KIADB allotment documents available", "Industrial zone — verify BESCOM/BWSSB dues",
            "SBI e-Auction",
            18500000, 1850000, 150000, 18500000,
            "16 Jan 2027", "18 Jan 2027", "2027-01-18T11:00:00Z", "Upcoming",
            "", "", "",
            "manual", now,
        ),
        (
            "BLR-PROP-ECITY-01", "Punjab National Bank", "Authorized Officer, Hosur Road",
            "2 BHK Flat — Electronic City Phase 1",
            "SOUTH", "ZONE2_ELECTRONIC_CITY",
            "Electronic City Phase 1", "Tower C, Flat 302, Electronics City Phase 1, Bengaluru – 560100",
            12.8399, 77.6760, "560100",
            "non_moveable", "residential", "flat_apartment", "na", "na",
            "2 BHK Flat · 1,050 Sq. Ft. · East Facing · Symbolic Possession",
            "Symbolic", "Society NOC required", "Maintenance dues pending — verify",
            "PNB e-Auction",
            7200000, 720000, 75000, 7200000,
            "10 Feb 2027", "12 Feb 2027", "2027-02-12T10:00:00Z", "Upcoming",
            "", "", "",
            "manual", now,
        ),

        # ── Zone 3 — Sarjapur Road ───────────────────────────────────────────
        (
            "BLR-PROP-103", "ICICI Bank", "Recovery Desk, Koramangala Branch",
            "Agricultural Land — Kasavanahalli, Sarjapur Road",
            "SOUTH", "ZONE3_SARJAPUR",
            "Kasavanahalli", "Survey No. 56/2, Kasavanahalli, Sarjapur Road, Bengaluru – 560035",
            12.9025, 77.7014, "560035",
            "non_moveable", "land", "agricultural_land", "na", "na",
            "Agricultural Land · 3 Acres · Survey No. 56/2 · North Facing · Physical Possession",
            "Physical", "Verify RTC and mutation records", "Agricultural assessment pending",
            "ICICI Bank e-Auction",
            9500000, 950000, 100000, 9500000,
            "20 Jan 2027", "22 Jan 2027", "2027-01-22T10:00:00Z", "Live Bidding",
            "", "", "",
            "manual", now,
        ),
        (
            "BLR-PROP-SAR-01", "Axis Bank", "Recovery Officer, HSR Branch",
            "3 BHK Flat — Bellandur, Sarjapur Road",
            "SOUTH", "ZONE3_SARJAPUR",
            "Bellandur", "Tower A, Flat 504, Bellandur, Bengaluru – 560103",
            12.9241, 77.6774, "560103",
            "non_moveable", "residential", "flat_apartment", "na", "na",
            "3 BHK Flat · 1,580 Sq. Ft. · West Facing · Gated Community",
            "Symbolic", "Encumbrance certificate available on request", "Society dues to be verified",
            "Axis Bank e-Auction",
            11200000, 1120000, 100000, 11200000,
            "25 Jan 2027", "27 Jan 2027", "2027-01-27T10:00:00Z", "Upcoming",
            "", "", "",
            "manual", now,
        ),

        # ── Zone 4 — Whitefield ──────────────────────────────────────────────
        (
            "BLR-PROP-104", "Bank of Baroda", "Recovery Officer, Whitefield Branch",
            "3 BHK Flat — Whitefield Main Road, Bengaluru",
            "EAST", "ZONE4_WHITEFIELD",
            "Whitefield", "Tower B, Flat 402, Whitefield Main Road, Bengaluru – 560066",
            12.9698, 77.7499, "560066",
            "non_moveable", "residential", "flat_apartment", "na", "na",
            "3 BHK Flat · 1,650 Sq. Ft. · East Facing · Symbolic Possession · Society Amenities",
            "Symbolic", "Verify society NOC and encumbrance certificate", "Maintenance dues pending — verify",
            "Bank of Baroda e-Auction",
            11500000, 1150000, 100000, 11500000,
            "16 Jan 2027", "18 Jan 2027", "2027-01-18T11:00:00Z", "Upcoming",
            "", "", "",
            "manual", now,
        ),
        (
            "BLR-PROP-WHITE-01", "Union Bank of India", "Recovery Officer, ITPL Branch",
            "Land for Lease — Varthur, Whitefield",
            "EAST", "ZONE4_WHITEFIELD",
            "Varthur", "Survey No. 89, Varthur Village, Whitefield, Bengaluru – 560087",
            12.9375, 77.7484, "560087",
            "non_moveable", "land", "land_for_lease", "na", "na",
            "Land for Lease · 2.5 Acres · DC Converted · Commercial Use · Long-Term Lease",
            "Physical", "Conversion order available", "Verify BBMP and BDA approvals",
            "Union Bank e-Auction",
            6500000, 650000, 50000, 6500000,
            "05 Feb 2027", "07 Feb 2027", "2027-02-07T10:00:00Z", "Upcoming",
            "", "", "",
            "manual", now,
        ),

        # ── Zone 5 — Devanahalli Airport ─────────────────────────────────────
        (
            "BLR-PROP-105", "Canara Bank", "Authorized Officer, Devanahalli Branch",
            "Agricultural Land — Devanahalli, Airport Corridor",
            "NORTH", "ZONE5_DEVANAHALLI",
            "Devanahalli Town", "Survey No. 45, Devanahalli Town, Bengaluru – 562110",
            13.2425, 77.7108, "562110",
            "non_moveable", "land", "agricultural_land", "na", "na",
            "Agricultural Land · 5 Acres · Airport Corridor · Survey No. 45 · Physical Possession",
            "Physical", "Verify RTC and mutation documents", "BIAAPA zone — high appreciation potential",
            "Canara Bank e-Auction",
            12000000, 1200000, 100000, 12000000,
            "28 Jan 2027", "30 Jan 2027", "2027-01-30T10:00:00Z", "Live Bidding",
            "", "", "",
            "manual", now,
        ),
        (
            "BLR-PROP-DEV-01", "HDFC Bank", "Recovery Officer, Yelahanka Branch",
            "Vacant Land / Fields — Jakkur, Devanahalli Corridor",
            "NORTH", "ZONE5_DEVANAHALLI",
            "Jakkur", "Survey No. 112, Jakkur Village, Bengaluru – 560064",
            13.0590, 77.5964, "560064",
            "non_moveable", "land", "vacant_land", "na", "na",
            "Vacant Land · 1.2 Acres · Residential Zone · BDA Developed Layout · Physical Possession",
            "Physical", "BDA approved layout — clear title", "Verify BBMP conversion",
            "HDFC Bank e-Auction",
            4800000, 480000, 50000, 4800000,
            "12 Feb 2027", "14 Feb 2027", "2027-02-14T10:00:00Z", "Upcoming",
            "", "", "",
            "manual", now,
        ),

        # ── Vehicles across zones ────────────────────────────────────────────
        (
            "BLR-2W-201", "ICICI Bank", "Recovery Desk, Yelahanka Branch",
            "Gearless Scooty (Petrol) — Yelahanka Stockyard",
            "NORTH", "ZONE5_DEVANAHALLI",
            "Yelahanka", "Yelahanka Two-Wheeler Recovery Yard, Bengaluru – 560064",
            13.1007, 77.5963, "560064",
            "moveable", "2_wheeler", "scooty", "non_electric", "petrol",
            "Scooty · 110cc–125cc · Petrol · KA Registration · 2019–2021 Model · As-Is-Where-Is",
            "Physical", "Yard auction — as-is-where-is condition", "RTO hypothecation NOC required from bank",
            "ICICI Bank Yard Auction",
            48000, 4800, 2000, 48000,
            "22 Jan 2027", "24 Jan 2027", "2027-01-24T10:00:00Z", "Live Bidding",
            "", "", "",
            "manual", now,
        ),
        (
            "BLR-4W-301", "Bank of Baroda", "Recovery Officer, North Zone",
            "Diesel SUV / MUV — Yelahanka Vehicle Yard",
            "NORTH", "ZONE5_DEVANAHALLI",
            "Yelahanka", "Yelahanka Vehicle Impound Yard, NH-44, Bengaluru – 560064",
            13.1007, 77.5963, "560064",
            "moveable", "4_wheeler", "suv_muv", "non_electric", "diesel",
            "SUV / MUV · 1500cc–2000cc Diesel · KA Registration · 2018–2020 Model · Yard Inspection Available",
            "Physical", "As-is-where-is — odometer & service history at yard", "RTO transfer + NOC required",
            "Bank of Baroda Yard Auction",
            780000, 78000, 25000, 780000,
            "27 Jan 2027", "29 Jan 2027", "2027-01-29T10:00:00Z", "Live Bidding",
            "", "", "",
            "manual", now,
        ),
        (
            "BLR-COM-401", "Union Bank of India", "Commercial Recovery Desk",
            "Diesel Truck / Lorry — Bommasandra Commercial Yard",
            "SOUTH", "ZONE2_ELECTRONIC_CITY",
            "Bommasandra", "Bommasandra Commercial Vehicle Yard, Bengaluru – 560099",
            12.8183, 77.6963, "560099",
            "moveable", "commercial_heavy", "lorry_truck", "non_electric", "diesel",
            "Truck / Lorry · 10–15 Ton Capacity · Diesel · KA Registration · Commercial Yard",
            "Physical", "As-is-where-is commercial yard sale", "Commercial vehicle transfer norms apply",
            "Union Bank Commercial Auction",
            950000, 95000, 25000, 950000,
            "28 Jan 2027", "30 Jan 2027", "2027-01-30T10:00:00Z", "Live Bidding",
            "", "", "",
            "manual", now,
        ),
    ]

    col_sql = ", ".join(columns)
    placeholders = ", ".join(["?"] * len(columns))
    sql = f"INSERT OR IGNORE INTO listings ({col_sql}) VALUES ({placeholders})"

    with get_conn() as conn:
        inserted = 0
        for idx, row in enumerate(listings, 1):
            assert len(row) == len(columns), (
                f"Row {idx} has {len(row)} values, expected {len(columns)}.\n"
                f"Row: {row}"
            )
            conn.execute(sql, row)
            inserted += 1

    print(f"✅ Seeded {inserted} listings (5 zones, all land categories).")
    print(f"   Zone coverage: MG Road, E-City, Sarjapur, Whitefield, Devanahalli")
    print(f"   Asset groups: residential, commercial, land (agri/industrial/lease/vacant), 2W, 4W, HCV")
    print(f"   Run: uvicorn server.main:app --reload")


if __name__ == "__main__":
    seed()
