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