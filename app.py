import base64
import binascii
import io
import os
import random
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import List, Literal
from dotenv import load_dotenv
from PIL import Image, UnidentifiedImageError

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

load_dotenv()
# This standalone demo has a legacy listing schema. Keep its data separate from
# the production server database configured by DATABASE_PATH.
DB_PATH = os.getenv("AUCTION_DEMO_DATABASE_PATH", "auction_v2.db")
os.makedirs("media", exist_ok=True)
os.makedirs("uploads/kyc", exist_ok=True)
PRIVATE_KYC_DIR = os.path.abspath(os.path.join("data", "private_kyc"))
os.makedirs(PRIVATE_KYC_DIR, exist_ok=True)

app = FastAPI(title="BidBengaluru — Bank Auction Portal")

def require_admin(x_admin_key: str | None = Header(default=None)):
    expected = os.getenv("ADMIN_API_KEY", "")
    if not expected:
        raise HTTPException(status_code=503, detail="Admin is not configured. Set ADMIN_API_KEY in the server environment.")
    import hmac
    if not x_admin_key or not hmac.compare_digest(x_admin_key, expected):
        raise HTTPException(status_code=401, detail="Admin key required.")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/media", StaticFiles(directory="media"), name="media")
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

BENGALURU_LOCALITIES = (
    "cubbon road", "shivajinagar", "tasker town", "commercial street", "infantry road", "cunningham road", "vasanth nagar",
    "brigade road", "residency road", "ashok nagar", "shanthala nagar", "richmond town", "langford town", "shanthi nagar",
    "trinity circle", "ulsoor", "halasuru", "victoria layout", "austin town", "cambridge layout", "indiranagar",
    "church street", "st. marks road", "lavelle road", "vittal mallya road", "kasturba road", "cubbon park", "vidhana soudha",
    "bommasandra", "hebbagodi", "chandapura", "surya city", "attibele", "electronic city", "veerasandra", "huskur", "rayasandra", "anekal road", "dommasandra",
    "neeladri nagar", "bettadasanapura", "hulimavu", "begur", "koppa gate", "jigani", "konappana agrahara", "singasandra", "kudlu gate", "bommanahalli",
    "haralur", "kasavanahalli", "hadosiddapura", "choodasandra", "gattahalli", "kodathi", "carmelaram", "doddakannelli", "kaikondrahalli", "sulikunte", "sarjapur", "chambenahalli", "bellandur", "iblur", "agara", "hsr layout", "jakkasandra", "koramangala", "kadubeesanahalli", "panathur", "devarabeesanahalli",
    "varthur", "ramagondanahalli", "siddapura", "borewell road", "thubarahalli", "gunjur", "kadugodi", "hopefarm", "channasandra", "seegehalli", "kannamangala", "soukya road", "hoskote", "hoodi", "mahadevapura", "brookefield", "aecs layout", "kundalahalli", "doddanekkundi", "garudacharpalya", "pattandur agrahara", "nallurhalli", "kr puram",
    "devanahalli", "sadahalli gate", "chikkajala", "bettahalsoor", "vidyanagar cross", "bagalur", "yelahanka", "jakkur", "boodihal", "budigere cross", "mandur", "sulibele", "aerospace park", "rajankunte", "doddaballapur road", "ivc road", "hegganahalli", "meenakunte", "avathi", "nandi hills", "karahalli", "vidyaranyapura", "swaghat layout",
    "j.p. nagar", "jp nagar", "j p nagar", "rajajinagar", "hebbal", "gandhi nagar", "srirampura", "thimmenahalli", "bengaluru"
)
OUTSIDE_BENGALURU = ("udupi", "ballari", "kalaburagi", "shorapur", "yadgir", "tumkur", "chikkamagaluru", "chitradurga", "hiriyur", "ranebennur")


def is_bengaluru_listing(item):
    """Fail closed on imported records that do not identify a Bengaluru locality."""
    text = " ".join(str(item.get(k) or "") for k in ("title", "area", "public_area", "exact_address", "location_or_yard")).lower()
    if any(name in text for name in OUTSIDE_BENGALURU):
        return False
    pin = str(item.get("pincode") or "")
    if pin.startswith("560") or pin.startswith("5621"):
        return True
    zone_key = str(item.get("zone_key") or "")
    if zone_key.startswith(("ZONE1_", "ZONE2_", "ZONE3_", "ZONE4_", "ZONE5_")):
        return True
    return any(place in text for place in BENGALURU_LOCALITIES)


def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def save_captured_image(data_url: str, kind: str, mobile: str) -> str:
    """Validate a camera image and save it outside the public static folders."""
    try:
        header, encoded = data_url.split(",", 1)
        raw = base64.b64decode(encoded, validate=True)
        if not raw or len(raw) > 8 * 1024 * 1024:
            raise ValueError("Image must be under 8 MB.")
        image = Image.open(io.BytesIO(raw))
        image_format = (image.format or "").upper()
        if image_format not in {"JPEG", "PNG", "WEBP"}:
            raise ValueError("Use a JPEG, PNG, or WebP camera image.")
        if image.width < 320 or image.height < 240:
            raise ValueError("Camera image resolution is too small. Retake the photo more clearly.")
        image.verify()
    except (ValueError, binascii.Error, UnidentifiedImageError, OSError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid {kind.replace('_', ' ')} camera image: {exc}")

    suffix = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}[image_format]
    filename = f"{kind}_{mobile}_{uuid.uuid4().hex}{suffix}"
    filepath = os.path.abspath(os.path.join(PRIVATE_KYC_DIR, filename))
    if os.path.commonpath([PRIVATE_KYC_DIR, filepath]) != PRIVATE_KYC_DIR:
        raise HTTPException(status_code=400, detail="Invalid image path.")
    with open(filepath, "wb") as image_file:
        image_file.write(raw)
    return filepath


def init_db():
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mobile TEXT UNIQUE NOT NULL,
                otp_code TEXT,
                otp_verified INTEGER DEFAULT 0,
                pan_number TEXT,
                face_photo_path TEXT,
                pan_card_photo_path TEXT,
                kyc_status TEXT DEFAULT 'pending',
                kyc_rejection_reason TEXT DEFAULT '',
                active_plan TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        user_cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "pan_card_photo_path" not in user_cols:
            conn.execute("ALTER TABLE users ADD COLUMN pan_card_photo_path TEXT")
        if "kyc_rejection_reason" not in user_cols:
            conn.execute("ALTER TABLE users ADD COLUMN kyc_rejection_reason TEXT DEFAULT ''")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS listings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                notice_code TEXT NOT NULL,
                bank_name TEXT NOT NULL,
                title TEXT NOT NULL,
                zone TEXT NOT NULL,
                area TEXT NOT NULL,
                move_type TEXT NOT NULL,
                wheel_group TEXT NOT NULL,
                item_kind TEXT NOT NULL,
                power_type TEXT NOT NULL,
                fuel_type TEXT NOT NULL,
                specs_summary TEXT NOT NULL,
                location_or_yard TEXT NOT NULL,
                base_price INTEGER NOT NULL,
                emd_amount INTEGER NOT NULL,
                min_increment INTEGER NOT NULL,
                highest_bid INTEGER NOT NULL,
                apply_by TEXT NOT NULL,
                auction_date TEXT NOT NULL,
                status TEXT DEFAULT 'Live Bidding',
                img1 TEXT,
                img2 TEXT,
                video TEXT,
                map_url TEXT DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS bids (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                listing_id INTEGER NOT NULL,
                bidder_mobile TEXT NOT NULL,
                amount INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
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
            CREATE TABLE IF NOT EXISTS enquiries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                listing_id INTEGER NOT NULL,
                buyer_name TEXT NOT NULL,
                buyer_phone TEXT NOT NULL,
                buyer_email TEXT,
                lead_source TEXT,
                note TEXT,
                follow_up_status TEXT DEFAULT 'New',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT UNIQUE NOT NULL,
                mobile TEXT NOT NULL,
                purpose TEXT NOT NULL,
                amount_inr INTEGER NOT NULL,
                method TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        listing_cols = {r["name"] for r in conn.execute("PRAGMA table_info(listings)").fetchall()}
        if "map_url" not in listing_cols:
            conn.execute("ALTER TABLE listings ADD COLUMN map_url TEXT DEFAULT ''")

        existing = conn.execute("SELECT COUNT(*) AS cnt FROM listings").fetchone()["cnt"]
        if existing == 0:
            conn.executemany(
                """
                INSERT INTO listings (
                    notice_code, bank_name, title, zone, area, move_type, wheel_group,
                    item_kind, power_type, fuel_type, specs_summary, location_or_yard,
                    base_price, emd_amount, min_increment, highest_bid, apply_by,
                    auction_date, status, img1, img2, video
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        "BLR-NM-101",
                        "Canara Bank",
                        "Swaghat Layout, Vidyaranyapura, Bengaluru",
                        "NORTH",
                        "vidyaranyapura swaghat layout bengaluru north",
                        "non_moveable",
                        "residential",
                        "individual_house",
                        "na",
                        "na",
                        "G+2 Home / Individual House • 1,200 Sq. Ft. • North Facing • Physical Possession",
                        "Swaghat Layout, Vidyaranyapura, Bengaluru",
                        16200000,
                        1620000,
                        100000,
                        16200000,
                        "31 Dec 2026",
                        "02 Jan 2027",
                        "Live Bidding",
                        "/media/swaghat-1.jpeg",
                        "/media/swaghat-2.jpeg",
                        "/media/swaghat-video.mp4",
                    ),
                    (
                        "BLR-2W-201",
                        "ICICI Bank",
                        "Gearless Scooter / Scooty — Hebbal, Bengaluru",
                        "NORTH",
                        "hebbal bengaluru north",
                        "moveable",
                        "2_wheeler",
                        "scooty",
                        "non_electric",
                        "petrol",
                        "Two-Wheelers • Gearless Scooter / Scooty • Petrol • KA Reg • Make/Model/Year on Inspection",
                        "Hebbal Two-Wheeler Yard, Bengaluru",
                        48000,
                        4800,
                        2000,
                        48000,
                        "22 Dec 2026",
                        "24 Dec 2026",
                        "Live Bidding",
                        "/media/swaghat-1.jpeg",
                        "",
                        "",
                    ),
                    (
                        "BLR-2W-202",
                        "Axis Bank",
                        "Commuter Bike — Rajajinagar, Bengaluru",
                        "WEST",
                        "rajajinagar bengaluru west",
                        "moveable",
                        "2_wheeler",
                        "commuter_bike",
                        "non_electric",
                        "petrol",
                        "Two-Wheelers • Commuter Bike • Petrol • KA Reg • Yard Pickup Available",
                        "Rajajinagar Stockyard, Bengaluru",
                        65000,
                        6500,
                        2000,
                        65000,
                        "22 Dec 2026",
                        "24 Dec 2026",
                        "Live Bidding",
                        "/media/swaghat-2.jpeg",
                        "",
                        "",
                    ),
                    (
                        "BLR-2W-203",
                        "HDFC Bank",
                        "Electric Two-Wheeler — Whitefield, Bengaluru",
                        "EAST",
                        "whitefield bengaluru east",
                        "moveable",
                        "2_wheeler",
                        "electric_2w",
                        "electric",
                        "electric",
                        "Two-Wheelers • Electric Two-Wheeler • Battery/Motor Check at Yard",
                        "Whitefield EV Recovery Yard, Bengaluru",
                        56000,
                        5600,
                        2000,
                        56000,
                        "25 Dec 2026",
                        "27 Dec 2026",
                        "Live Bidding",
                        "/media/swaghat-1.jpeg",
                        "",
                        "",
                    ),
                    (
                        "BLR-4W-301",
                        "Bank of Baroda",
                        "SUV / MUV Car (Diesel) — Yelahanka, Bengaluru",
                        "NORTH",
                        "yelahanka bengaluru north",
                        "moveable",
                        "4_wheeler",
                        "suv_muv",
                        "non_electric",
                        "diesel",
                        "Four-Wheelers (Passenger) • SUV / MUV • Diesel • KA Reg • Yard Details Included",
                        "Yelahanka Vehicle Yard, Bengaluru",
                        780000,
                        78000,
                        25000,
                        780000,
                        "27 Dec 2026",
                        "29 Dec 2026",
                        "Live Bidding",
                        "/media/swaghat-1.jpeg",
                        "",
                        "",
                    ),
                    (
                        "BLR-COM-401",
                        "Union Bank of India",
                        "Truck / Lorry (Diesel) — Koramangala / South Yard",
                        "SOUTH",
                        "koramangala bengaluru south",
                        "moveable",
                        "commercial_heavy",
                        "lorry_truck",
                        "non_electric",
                        "diesel",
                        "Commercial & Heavy Vehicles • Truck / Lorry • Diesel • KA Reg • Commercial Yard",
                        "South Bengaluru Commercial Yard",
                        950000,
                        95000,
                        25000,
                        950000,
                        "28 Dec 2026",
                        "30 Dec 2026",
                        "Live Bidding",
                        "/media/swaghat-2.jpeg",
                        "",
                        "",
                    ),
                ],
            )
        conn.commit()


init_db()


class ConnectionManager:
    def __init__(self):
        self.active: List[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.append(ws)
        await self.broadcast({"type": "visitor_count", "count": len(self.active)})

    async def disconnect(self, ws: WebSocket):
        if ws in self.active:
            self.active.remove(ws)
        await self.broadcast({"type": "visitor_count", "count": len(self.active)})

    async def broadcast(self, payload: dict):
        stale = []
        for ws in self.active:
            try:
                await ws.send_json(payload)
            except Exception:
                stale.append(ws)
        for ws in stale:
            if ws in self.active:
                self.active.remove(ws)


manager = ConnectionManager()


class OtpSendRequest(BaseModel):
    mobile: str = Field(..., min_length=10, max_length=15)


class OtpVerifyRequest(BaseModel):
    mobile: str = Field(..., min_length=10, max_length=15)
    otp_code: str = Field(..., min_length=6, max_length=6)


class KycRequest(BaseModel):
    mobile: str = Field(..., min_length=10, max_length=15)
    pan_number: str = Field(..., pattern=r"^[A-Z]{5}[0-9]{4}[A-Z]{1}$")
    face_image_base64: str = Field(..., min_length=20)


class ListingCreateRequest(BaseModel):
    notice_code: str
    bank_name: str
    title: str
    zone: str = "NORTH"
    area: str
    move_type: str
    wheel_group: str
    item_kind: str
    power_type: str = "na"
    fuel_type: str = "na"
    specs_summary: str
    location_or_yard: str
    base_price: int = Field(..., gt=0)
    emd_amount: int = Field(..., gt=0)
    min_increment: int = Field(5000, gt=0)
    apply_by: str
    auction_date: str
    status: str = "Live Bidding"
    img1: str = ""
    img2: str = ""
    video: str = ""
    map_url: str = ""


class MapPinUpdateRequest(BaseModel):
    map_url: str = Field(..., min_length=8, max_length=1000)

class BidRequest(BaseModel):
    listing_id: int
    bidder_mobile: str = Field(..., min_length=10, max_length=15)
    amount: int = Field(..., gt=0)


class WatchlistRequest(BaseModel):
    mobile: str = Field(..., min_length=10, max_length=15)
    listing_id: int


class PaymentOrderRequest(BaseModel):
    mobile: str = Field(..., min_length=10, max_length=15)
    purpose: str
    amount_inr: int = Field(..., gt=0)
    method: str = "UPI / QR"


class EnquiryRequest(BaseModel):
    listing_id: int = 1
    buyer_name: str = Field(..., min_length=1)
    buyer_phone: str = Field(..., min_length=10, max_length=15)
    buyer_email: str = ""
    lead_source: str = "Direct Website"
    note: str = ""


class LeadStatusUpdate(BaseModel):
    follow_up_status: str


@app.get("/")
def serve_frontend():
    return FileResponse("index.html")


@app.get("/api/listings")
def list_listings():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM listings ORDER BY id ASC").fetchall()
        return [item for item in (dict(r) for r in rows) if is_bengaluru_listing(item)]


@app.post("/api/listings")
def create_listing(req: ListingCreateRequest, _admin=Depends(require_admin)):
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO listings (
                notice_code, bank_name, title, zone, area, move_type, wheel_group,
                item_kind, power_type, fuel_type, specs_summary, location_or_yard,
                base_price, emd_amount, min_increment, highest_bid, apply_by,
                auction_date, status, img1, img2, video, map_url
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                req.notice_code,
                req.bank_name,
                req.title,
                req.zone.upper(),
                req.area.lower(),
                req.move_type,
                req.wheel_group,
                req.item_kind,
                req.power_type,
                req.fuel_type,
                req.specs_summary,
                req.location_or_yard,
                req.base_price,
                req.emd_amount,
                req.min_increment,
                req.base_price,
                req.apply_by,
                req.auction_date,
                req.status,
                req.img1,
                req.img2,
                req.video,
                req.map_url,
            ),
        )
        conn.commit()
        return {"status": "created", "id": cur.lastrowid}


@app.patch("/api/listings/{listing_id}/map-pin")
def update_listing_map_pin(listing_id: int, req: MapPinUpdateRequest, _admin=Depends(require_admin)):
    if not req.map_url.startswith(("https://www.google.com/maps", "https://maps.google.com", "https://maps.app.goo.gl/")):
        raise HTTPException(status_code=400, detail="Use a Google Maps link copied from the official auction notice.")
    with get_conn() as conn:
        cur = conn.execute("UPDATE listings SET map_url = ? WHERE id = ?", (req.map_url, listing_id))
        conn.commit()
        if not cur.rowcount:
            raise HTTPException(status_code=404, detail="Listing not found.")
    return {"status": "updated", "id": listing_id}


@app.get("/api/bids/{listing_id}")
def list_bids(listing_id: int):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT bidder_mobile, amount, created_at FROM bids WHERE listing_id = ? ORDER BY id DESC LIMIT 10",
            (listing_id,),
        ).fetchall()
        result = []
        for r in rows:
            mob = r["bidder_mobile"]
            masked = ("*" * max(0, len(mob) - 4)) + mob[-4:]
            result.append({"bidder": masked, "amount": r["amount"], "created_at": r["created_at"]})
        return result


@app.post("/api/auth/send-otp")
def send_otp(req: OtpSendRequest):
    otp = f"{random.randint(100000, 999999)}"
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        existing = conn.execute("SELECT id FROM users WHERE mobile = ?", (req.mobile,)).fetchone()
        if existing:
            conn.execute(
                "UPDATE users SET otp_code = ?, otp_verified = 0 WHERE mobile = ?",
                (otp, req.mobile),
            )
        else:
            conn.execute(
                "INSERT INTO users (mobile, otp_code, otp_verified, created_at) VALUES (?, ?, 0, ?)",
                (req.mobile, otp, now),
            )
        conn.commit()
    return {"status": "otp_sent", "mobile": req.mobile, "demo_otp": otp}


@app.post("/api/auth/verify-otp")
def verify_otp(req: OtpVerifyRequest):
    with get_conn() as conn:
        user = conn.execute("SELECT * FROM users WHERE mobile = ?", (req.mobile,)).fetchone()
        if not user or user["otp_code"] != req.otp_code:
            raise HTTPException(status_code=400, detail="Invalid OTP code.")
        conn.execute("UPDATE users SET otp_verified = 1 WHERE mobile = ?", (req.mobile,))
        conn.commit()
        updated = conn.execute(
            "SELECT mobile, otp_verified, pan_number, face_photo_path, kyc_status, active_plan FROM users WHERE mobile = ?",
            (req.mobile,),
        ).fetchone()
    return dict(updated)


@app.post("/api/kyc/submit")
def submit_kyc(req: KycRequest):
    with get_conn() as conn:
        user = conn.execute("SELECT * FROM users WHERE mobile = ?", (req.mobile,)).fetchone()
        if not user or not user["otp_verified"]:
            raise HTTPException(status_code=403, detail="Verify mobile OTP before completing KYC.")
        try:
            header, b64data = (
                req.face_image_base64.split(",", 1)
                if "," in req.face_image_base64
                else ("", req.face_image_base64)
            )
            ext = "png" if "png" in header else "jpg"
            filename = f"kyc_{req.mobile}_{int(datetime.now().timestamp())}.{ext}"
            filepath = os.path.join("uploads", "kyc", filename)
            with open(filepath, "wb") as f:
                f.write(base64.b64decode(b64data))
            public_path = f"/uploads/kyc/{filename}"
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid face photo image data.")

        conn.execute(
            """
            UPDATE users
            SET pan_number = ?, face_photo_path = ?, kyc_status = 'verified_demo'
            WHERE mobile = ?
            """,
            (req.pan_number, public_path, req.mobile),
        )
        conn.commit()
    return {"status": "verified_demo", "pan_number": req.pan_number, "face_photo_path": public_path}


@app.post("/api/bids")
async def create_bid(req: BidRequest):
    with get_conn() as conn:
        user = conn.execute("SELECT * FROM users WHERE mobile = ?", (req.bidder_mobile,)).fetchone()
        if not user or not user["otp_verified"]:
            raise HTTPException(status_code=403, detail="Please verify your mobile OTP before placing a bid.")
        item = conn.execute("SELECT * FROM listings WHERE id = ?", (req.listing_id,)).fetchone()
        if not item:
            raise HTTPException(status_code=404, detail="Listing not found.")
        min_allowed = item["highest_bid"] + item["min_increment"]
        if req.amount < min_allowed:
            raise HTTPException(
                status_code=400,
                detail=f"Minimum bid required is ₹{min_allowed:,} (current highest + ₹{item['min_increment']:,} increment).",
            )
        now = datetime.now(timezone.utc).isoformat()
        conn.execute("UPDATE listings SET highest_bid = ? WHERE id = ?", (req.amount, req.listing_id))
        conn.execute(
            "INSERT INTO bids (listing_id, bidder_mobile, amount, created_at) VALUES (?, ?, ?, ?)",
            (req.listing_id, req.bidder_mobile, req.amount, now),
        )
        conn.commit()

    payload = {
        "type": "bid_update",
        "listing_id": req.listing_id,
        "highest_bid": req.amount,
        "created_at": now,
    }
    await manager.broadcast(payload)
    return payload


@app.get("/api/watchlist/{mobile}")
def get_watchlist(mobile: str):
    with get_conn() as conn:
        rows = conn.execute("SELECT listing_id FROM watchlist WHERE mobile = ?", (mobile,)).fetchall()
        return [r["listing_id"] for r in rows]


@app.post("/api/watchlist/toggle")
def toggle_watchlist(req: WatchlistRequest):
    with get_conn() as conn:
        existing = conn.execute(
            "SELECT id FROM watchlist WHERE mobile = ? AND listing_id = ?",
            (req.mobile, req.listing_id),
        ).fetchone()
        if existing:
            conn.execute("DELETE FROM watchlist WHERE id = ?", (existing["id"],))
            saved = False
        else:
            conn.execute(
                "INSERT INTO watchlist (mobile, listing_id) VALUES (?, ?)",
                (req.mobile, req.listing_id),
            )
            saved = True
        conn.commit()
    return {"saved": saved, "listing_id": req.listing_id}


@app.post("/api/payments/create-order")
def create_payment_order(req: PaymentOrderRequest):
    order_id = f"ORD-{int(datetime.now().timestamp())}-{random.randint(100, 999)}"
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO payments (order_id, mobile, purpose, amount_inr, method, status, created_at)
            VALUES (?, ?, ?, ?, ?, 'paid_demo', ?)
            """,
            (order_id, req.mobile, req.purpose, req.amount_inr, req.method, now),
        )
        if "Subscription" in req.purpose:
            conn.execute("UPDATE users SET active_plan = ? WHERE mobile = ?", (req.purpose, req.mobile))
        conn.commit()
    return {
        "order_id": order_id,
        "status": "paid_demo",
        "purpose": req.purpose,
        "amount_inr": req.amount_inr,
    }


@app.get("/api/enquiries")
def list_enquiries(_admin=Depends(require_admin)):
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM enquiries ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]


@app.post("/api/enquiries")
async def create_enquiry(req: EnquiryRequest):
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO enquiries (
                listing_id, buyer_name, buyer_phone, buyer_email, lead_source, note, follow_up_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'New', ?)
            """,
            (req.listing_id, req.buyer_name, req.buyer_phone, req.buyer_email, req.lead_source, req.note, now),
        )
        conn.commit()
        lead_id = cur.lastrowid
    await manager.broadcast({"type": "new_enquiry", "id": lead_id})
    return {"status": "saved", "id": lead_id}


@app.patch("/api/enquiries/{lead_id}")
def update_enquiry_status(lead_id: int, req: LeadStatusUpdate, _admin=Depends(require_admin)):
    allowed = {"New", "Contacted", "Site Visit Scheduled", "Closed"}
    if req.follow_up_status not in allowed:
        raise HTTPException(status_code=400, detail="Invalid status.")
    with get_conn() as conn:
        conn.execute("UPDATE enquiries SET follow_up_status = ? WHERE id = ?", (req.follow_up_status, lead_id))
        conn.commit()
    return {"status": "updated", "id": lead_id, "follow_up_status": req.follow_up_status}


@app.get("/api/stats")
def get_stats():
    listing_count = len(list_listings())
    with get_conn() as conn:
        return {
            "listings_count": listing_count,
            "enquiries_count": conn.execute("SELECT COUNT(*) AS c FROM enquiries").fetchone()["c"],
            "bids_count": conn.execute("SELECT COUNT(*) AS c FROM bids").fetchone()["c"],
            "active_visitors": len(manager.active),
        }


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await manager.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        await manager.disconnect(ws)
