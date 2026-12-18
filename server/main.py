from typing import Set

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from server.config import settings
from server.db import get_conn, init_db
from server.routes import auth_kyc, bids, listings, subscriptions, enquiries, payments, watchlist, admin, notifications
from server.routes.listings import zones_router

app = FastAPI(
    title=settings.APP_NAME,
    description="BidBengaluru — Bank Auction Property & Asset Portal",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static file mounts
app.mount("/public", StaticFiles(directory=str(settings.PUBLIC_DIR)), name="public")
app.mount("/media", StaticFiles(directory=str(settings.MEDIA_DIR)), name="media")
app.mount("/uploads", StaticFiles(directory=str(settings.UPLOADS_DIR)), name="uploads")

SRC_DIR = settings.BASE_DIR / "src"
if SRC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(SRC_DIR)), name="static")

# API Routers
app.include_router(auth_kyc.router)
app.include_router(listings.router)
app.include_router(zones_router)
app.include_router(subscriptions.router)
app.include_router(bids.router)
app.include_router(enquiries.router)
app.include_router(payments.router)
app.include_router(watchlist.router)
app.include_router(admin.router)
app.include_router(notifications.router)


# ── WebSocket Manager ─────────────────────────────────────────────────────────

class ConnectionManager:
    def __init__(self):
        self.active: Set[WebSocket] = set()

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.add(ws)
        await self.broadcast({"type": "visitor_count", "count": len(self.active)})

    def disconnect(self, ws: WebSocket):
        self.active.discard(ws)

    async def broadcast(self, message: dict):
        stale = []
        for ws in list(self.active):
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.active.discard(ws)

    async def broadcast_bid(self, listing_id: int, amount: int, bidder_last4: str):
        await self.broadcast({
            "type": "new_bid",
            "listing_id": listing_id,
            "amount": amount,
            "bidder": f"XXXXXX{bidder_last4}",
        })


ws_manager = ConnectionManager()


# ── Startup ───────────────────────────────────────────────────────────────────

@app.on_event("startup")
def on_startup():
    init_db()

    import threading

    # ── Foreclosure sync scheduler ────────────────────────────────────────────
    if settings.FORECLOSURE_LOGIN_URL:
        from server.workers.foreclosure_sync import run_sync

        def _foreclosure_scheduler():
            import time
            interval = settings.FORECLOSURE_SYNC_INTERVAL_MINUTES * 60
            while True:
                try:
                    run_sync(dry_run=False, ws_broadcast_fn=ws_manager.broadcast)
                except Exception as e:
                    import logging
                    logging.getLogger("foreclosure_sync").error(f"Sync error: {e}")
                time.sleep(interval)

        t1 = threading.Thread(target=_foreclosure_scheduler, daemon=True, name="foreclosure-sync")
        t1.start()

    # ── Auction auto-expiry + reminder scheduler ──────────────────────────────
    from server.workers.auction_scheduler import run_scheduler

    def _auction_scheduler():
        run_scheduler(ws_broadcast_fn=ws_manager.broadcast)

    t2 = threading.Thread(target=_auction_scheduler, daemon=True, name="auction-scheduler")
    t2.start()


# ── Health & Stats ────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "ok", "app": settings.APP_NAME, "env": settings.ENV, "version": "2.0"}


@app.get("/api/stats")
def stats():
    with get_conn() as conn:
        listings_count = conn.execute("SELECT COUNT(*) AS c FROM listings").fetchone()["c"]
        live_count = conn.execute("SELECT COUNT(*) AS c FROM listings WHERE status = 'Live Bidding'").fetchone()["c"]
        enquiries_count = conn.execute("SELECT COUNT(*) AS c FROM enquiries").fetchone()["c"]
        users_count = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        verified_count = conn.execute("SELECT COUNT(*) AS c FROM users WHERE kyc_status = 'verified'").fetchone()["c"]
    return {
        "listings_count": listings_count,
        "live_listings": live_count,
        "enquiries_count": enquiries_count,
        "users_count": users_count,
        "verified_users": verified_count,
        "live_visitors": len(ws_manager.active),
    }


# ── Frontend Serving ──────────────────────────────────────────────────────────

@app.get("/")
def serve_index():
    src_index = settings.BASE_DIR / "src" / "index.html"
    if src_index.exists():
        return FileResponse(str(src_index))
    root_index = settings.BASE_DIR / "index.html"
    if root_index.exists():
        return FileResponse(str(root_index))
    return PlainTextResponse("BidBengaluru API running. Add src/index.html for the UI.", status_code=200)


@app.get("/admin")
def serve_admin():
    admin_html = settings.BASE_DIR / "src" / "admin.html"
    if admin_html.exists():
        return FileResponse(str(admin_html))
    return PlainTextResponse("Admin UI not found. Create src/admin.html.", status_code=404)


# ── WebSocket ─────────────────────────────────────────────────────────────────

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws_manager.connect(ws)
    try:
        while True:
            data = await ws.receive_json()
            # Clients can send: {"type": "ping"} to keep alive
            if data.get("type") == "ping":
                await ws.send_json({"type": "pong"})
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)
        await ws_manager.broadcast({"type": "visitor_count", "count": len(ws_manager.active)})
    except Exception:
        ws_manager.disconnect(ws)
