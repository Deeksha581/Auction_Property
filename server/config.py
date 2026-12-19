import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings:
    BASE_DIR: Path = BASE_DIR
    APP_NAME: str = os.getenv("APP_NAME", "BidBengaluru")
    ENV: str = os.getenv("ENV", "development")
    PORT: int = int(os.getenv("PORT", "8000"))

    JWT_SECRET: str = os.getenv("JWT_SECRET", "dev-only-secret-change-in-prod")
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "1440"))
    OTP_EXPIRE_MINUTES: int = int(os.getenv("OTP_EXPIRE_MINUTES", "5"))
    ADMIN_KEY: str = os.getenv("ADMIN_KEY", "bidblr-admin-2026")

    DATABASE_PATH: str = os.getenv("DATABASE_PATH", str(BASE_DIR / "data" / "auction.db"))

    SMS_API_KEY: str = os.getenv("SMS_API_KEY", "")
    SMS_SENDER_ID: str = os.getenv("SMS_SENDER_ID", "BIDBLR")

    RAZORPAY_KEY_ID: str = os.getenv("RAZORPAY_KEY_ID", "")
    RAZORPAY_KEY_SECRET: str = os.getenv("RAZORPAY_KEY_SECRET", "")
    RAZORPAY_WEBHOOK_SECRET: str = os.getenv("RAZORPAY_WEBHOOK_SECRET", "")

    MAPS_API_KEY: str = os.getenv("MAPS_API_KEY", "")

    # ── Foreclosure sync credentials (never hardcode — always from .env) ──────
    FORECLOSURE_LOGIN_URL: str = os.getenv("FORECLOSURE_LOGIN_URL", "")
    FORECLOSURE_EMAIL: str = os.getenv("FORECLOSURE_EMAIL", "")
    FORECLOSURE_PASSWORD: str = os.getenv("FORECLOSURE_PASSWORD", "")
    FORECLOSURE_SYNC_INTERVAL_MINUTES: int = int(os.getenv("FORECLOSURE_SYNC_INTERVAL_MINUTES", "60"))

    # Directories
    DATA_DIR: Path = BASE_DIR / "data"
    LOGS_DIR: Path = BASE_DIR / "logs"
    PUBLIC_DIR: Path = BASE_DIR / "public"
    MEDIA_DIR: Path = PUBLIC_DIR / "media"
    UPLOADS_DIR: Path = BASE_DIR / "uploads"
    KYC_DIR: Path = UPLOADS_DIR / "kyc"
    DOCS_DIR: Path = UPLOADS_DIR / "documents"
    RECEIPTS_DIR: Path = UPLOADS_DIR / "receipts"
    FIELD_VISITS_DIR: Path = UPLOADS_DIR / "field_visits"

    # ── 5 Bengaluru Zones ─────────────────────────────────────────────────────
    # Each zone has: label, color (hex), and all known localities
    ZONES = {
        "ZONE1_MG_ROAD": {
            "label": "Zone 1 — MG Road (CBD)",
            "short": "MG Road",
            "color": "#2ecc71",
            "color_dark": "#1a8a4a",
            "localities": [
                # North
                "Cubbon Road", "Shivajinagar", "Tasker Town", "Commercial Street",
                "Infantry Road", "Cunningham Road", "Vasanth Nagar",
                "Sadashivanagar", "Malleshwaram", "Rajajinagar",
                "Basaveshwara Nagar", "Vijayanagar", "Yeshwanthpur",
                "Yeshwanthpura", "Peenya", "Tumkur Road", "Magadi Road",
                # South
                "Brigade Road", "Residency Road", "Ashok Nagar", "Shanthala Nagar",
                "Richmond Town", "Langford Town", "Shanthi Nagar",
                "Jayanagar", "JP Nagar", "J P Nagar", "Banashankari",
                "Basavanagudi", "BTM Layout", "BTM",
                # East
                "Trinity Circle", "Ulsoor", "Halasuru", "Victoria Layout",
                "Austin Town", "Cambridge Layout", "Indiranagar",
                # West
                "Church Street", "St Marks Road", "Lavelle Road",
                "Vittal Mallya Road", "Kasturba Road", "Cubbon Park", "Vidhana Soudha",
                "MG Road", "M G Road", "Jaya Chamarajendra Road",
            ],
        },
        "ZONE2_ELECTRONIC_CITY": {
            "label": "Zone 2 — Electronic City",
            "short": "Electronic City",
            "color": "#e67e22",
            "color_dark": "#a05000",
            "localities": [
                # South
                "Bommasandra", "Hebbagodi", "Chandapura", "Surya City", "Attibele",
                # East
                "Electronic City Phase 1", "Electronic City Phase 2",
                "Veerasandra", "Huskur", "Rayasandra", "Anekal Road", "Dommasandra",
                "Anekal",
                # West
                "Neeladri Nagar", "Bettadasanapura", "Hulimavu", "Begur",
                "Koppa Gate", "Jigani", "Gottigere", "Hongasandra",
                # North border
                "Konappana Agrahara", "Singasandra", "Kudlu Gate", "Kudlu",
                "Bommanahalli", "Hosur Road", "Bannerghatta Road", "Bannerghatta",
            ],
        },
        "ZONE3_SARJAPUR": {
            "label": "Zone 3 — Sarjapur Road",
            "short": "Sarjapur Road",
            "color": "#9b59b6",
            "color_dark": "#6c3483",
            "localities": [
                # South
                "Haralur Road", "Haralur", "Harlur", "Kasavanahalli",
                "Hadosiddapura", "Choodasandra", "Gattahalli", "Kodathi",
                # East
                "Carmelaram", "Doddakannelli", "Kaikondrahalli", "Sulikunte",
                "Sarjapur Town", "Sarjapur Road", "Sarjapur", "Chambenahalli",
                # West
                "Bellandur", "Iblur Junction", "Iblur", "Agara",
                "HSR Layout", "HSR", "Jakkasandra", "Koramangala",
                "BTM Layout", "Silk Board",
                # North
                "Kadubeesanahalli", "Panathur", "Devarabeesanahalli",
                "ORR", "Outer Ring Road", "Marathahalli",
            ],
        },
        "ZONE4_WHITEFIELD": {
            "label": "Zone 4 — Whitefield",
            "short": "Whitefield",
            "color": "#00bcd4",
            "color_dark": "#007a8c",
            "localities": [
                # South
                "Varthur Kodi", "Varthur", "Ramagondanahalli", "Siddapura",
                "Borewell Road", "Thubarahalli", "Gunjur",
                # East
                "Kadugodi", "Hopefarm Junction", "Hopefarm", "Channasandra",
                "Seegehalli", "Kannamangala", "Soukya Road", "Hoskote",
                # West
                "Hoodi", "Mahadevapura", "Brookefield", "AECS Layout",
                "Kundalahalli", "Doddanekkundi", "Garudacharpalya",
                # North
                "Pattandur Agrahara", "Nallurhalli", "KR Puram", "K R Puram",
                "ITPL", "EPIP Zone", "EPIP", "Whitefield Main Road", "Whitefield",
                "KR Puram Hobli",
            ],
        },
        "ZONE5_DEVANAHALLI": {
            "label": "Zone 5 — Devanahalli Airport",
            "short": "Devanahalli",
            "color": "#34495e",
            "color_dark": "#1a2530",
            "localities": [
                # South
                "Sadahalli Gate", "Sadahalli", "Chikkajala", "Bettahalsoor",
                "Vidyanagar Cross", "Bagalur", "Yelahanka", "Jakkur",
                "Hebbal", "Kogilu", "Thanisandra", "Kalyan Nagar",
                "RT Nagar", "Banaswadi", "Vidyaranyapura",
                # East
                "Devanahalli Town", "Devanahalli", "Boodihal", "Budigere Cross",
                "Budigere", "Mandur", "Sulibele", "Aerospace Park", "KIADB",
                # West
                "Rajankunte", "Doddaballapur Road", "Doddaballapur", "IVC Road",
                "Hegganahalli", "Meenakunte",
                # North
                "Avathi", "Nandi Hills", "Karahalli",
                "Kempegowda International Airport",
            ],
        },
    }

    # ── Full Asset Taxonomy ───────────────────────────────────────────────────
    # asset_group → item_kind values
    ASSET_TAXONOMY = {
        # Moveable
        "2_wheeler": {
            "label": "Two-Wheelers",
            "move_type": "moveable",
            "kinds": {
                "scooty":        "Scooter / Scooty",
                "commuter_bike": "Commuter Bike",
                "sport_cruiser": "Sport / Cruiser Bike",
                "electric_2w":   "Electric Two-Wheeler",
            },
        },
        "4_wheeler": {
            "label": "Cars / Four-Wheelers",
            "move_type": "moveable",
            "kinds": {
                "hatchback":   "Hatchback",
                "sedan":       "Sedan",
                "suv_muv":     "SUV / MUV",
                "luxury_car":  "Luxury Car",
                "fleet_taxi":  "Fleet / Taxi",
                "electric_car":"Electric Car",
            },
        },
        "commercial_heavy": {
            "label": "Commercial Vehicles",
            "move_type": "moveable",
            "kinds": {
                "delivery_van": "Delivery Van",
                "pickup_lcv":   "Pickup / LCV",
                "lorry_truck":  "Truck / Lorry",
                "bus":          "Bus",
                "construction": "Construction Vehicle",
            },
        },
        # Non-moveable — Residential
        "residential": {
            "label": "Residential Properties",
            "move_type": "non_moveable",
            "kinds": {
                "flat_apartment":   "Flat / Apartment",
                "individual_house": "Individual House / Villa",
                "residential_plot": "Residential Plot / Site",
                "farmhouse":        "Farmhouse",
                "row_house":        "Row House / Townhouse",
            },
        },
        # Non-moveable — Commercial
        "commercial_land": {
            "label": "Commercial Properties",
            "move_type": "non_moveable",
            "kinds": {
                "office_space":         "Office Space",
                "retail_shop":          "Retail Shop / Showroom",
                "commercial_building":  "Commercial Building",
                "industrial_plot":      "Industrial Plot / Shed",
                "warehouse":            "Warehouse / Godown",
            },
        },
        # Non-moveable — Land (NEW)
        "land": {
            "label": "Land",
            "move_type": "non_moveable",
            "kinds": {
                "agricultural_land": "Agricultural Land",
                "industrial_land":   "Industrial Land",
                "land_for_lease":    "Land for Lease",
                "vacant_land":       "Vacant Land / Fields",
                "layout_plot":       "Layout Plot / BDA Site",
                "converted_land":    "DC Converted Land",
            },
        },
        # Other Assets
        "other_assets": {
            "label": "Other Assets",
            "move_type": "moveable",
            "kinds": {
                "plant_machinery": "Plant & Machinery",
                "gold_valuables":  "Gold / Valuables",
                "equipment":       "Equipment / Tools",
            },
        },
    }

    # Subscription tier permissions (enforced server-side)
    PLAN_PERMISSIONS = {
        "free": {
            "exact_location": False,
            "map_coordinates": False,
            "documents_download": False,
            "live_bidding": False,
            "proxy_bidding": False,
        },
        "basic_buyer": {
            "exact_location": True,
            "map_coordinates": True,
            "documents_download": False,
            "live_bidding": False,
            "proxy_bidding": False,
        },
        "pro_auction_pass": {
            "exact_location": True,
            "map_coordinates": True,
            "documents_download": True,
            "live_bidding": True,
            "proxy_bidding": True,
        },
        "investor_annual": {
            "exact_location": True,
            "map_coordinates": True,
            "documents_download": True,
            "live_bidding": True,
            "proxy_bidding": True,
        },
    }


settings = Settings()

for d in (
    settings.DATA_DIR,
    settings.LOGS_DIR,
    settings.MEDIA_DIR,
    settings.KYC_DIR,
    settings.DOCS_DIR,
    settings.RECEIPTS_DIR,
    settings.FIELD_VISITS_DIR,
):
    d.mkdir(parents=True, exist_ok=True)
