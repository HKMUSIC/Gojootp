# api.py
# Telegram OTP pull-API for ONE account (Render-ready, no env vars)

from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse
from telethon import TelegramClient, events
import re
from datetime import datetime, timezone

# ---------- EDIT THESE TWO ONLY ----------
API_ID = 13462172                 # <- your app id (integer, from my.telegram.org)
API_HASH = "61e3e4a3c4d1a6dd220d8771487ba691"    # <- your app hash (string)
SESSION_BASENAME = "+919236332343"   # <- EXACT basename of your .session file (without .session)
# ----------------------------------------

app = FastAPI(title="Telegram OTP API", version="1.0.0")

# in-memory store for latest OTP per number
# structure: { "+91XXXXXXXXXX": {"otp": "12345", "text": "...", "from": 777000, "at": ISO8601 } }
otp_store = {}

client = TelegramClient(SESSION_BASENAME, API_ID, API_HASH)

def now_iso():
    return datetime.now(timezone.utc).isoformat()

def normalize_query_number(n: str) -> str:
    """Accept with or without +; store as +CCXXXXXXXXXX."""
    n = n.strip()
    if not n.startswith("+"):
        n = "+" + n
    return n

@app.on_event("startup")
async def on_startup():
    # Connect using the bundled .session file
    await client.connect()

    # If the session is invalid/missing, this will be False and we can fail fast
    if not await client.is_user_authorized():
        # NOTE: We deliberately crash here so Render logs show what's wrong.
        #       Fix by generating a valid .session locally and committing it.
        raise RuntimeError(
            "Session is not authorized. Generate the .session locally and include it in the repo."
        )

    me = await client.get_me()
    my_phone = getattr(me, "phone", None)
    print(f"✅ Telegram client connected as {me.first_name or me.username} (phone: +{my_phone})")

    # Listen ONLY to Telegram service (777000) to avoid noise
    @client.on(events.NewMessage(incoming=True, from_users=777000))
    async def service_handler(event):
        text = event.raw_text or ""
        # Extract first 5- or 6-digit code
        m = re.search(r"\b(\d{5,6})\b", text)
        code = m.group(1) if m else None

        # Some installs return phone without +; normalize with +
        phone_key = normalize_query_number("+" + str(my_phone))

        otp_store[phone_key] = {
            "otp": code or "",
            "text": text,
            "from": 777000,
            "at": now_iso(),
        }
        print(f"📩 OTP captured for {phone_key}: {otp_store[phone_key]}")

    # Keep client running in background
    await client.start()
    # (uvicorn will keep the process alive; the handler remains active)

@app.get("/", tags=["health"])
async def health():
    return {"status": "ok", "service": "Telegram OTP API", "at": now_iso()}

@app.get("/get-otp", tags=["otp"])
async def get_otp(number: str = Query(..., description="Phone number with or without +")):
    """
    Pull-style endpoint:
    - If OTP already captured → returns it.
    - Else → status=waiting
    """
    key = normalize_query_number(number)
    data = otp_store.get(key)
    if not data:
        return JSONResponse({"status": "waiting", "number": key, "at": now_iso()})
    return JSONResponse({"status": "success", "number": key, **data})

@app.get("/clear-otp", tags=["otp"])
async def clear_otp(number: str = Query(...)):
    """
    Optional: clear stored OTP for a number after you deliver it to the buyer.
    """
    key = normalize_query_number(number)
    existed = key in otp_store
    if existed:
        del otp_store[key]
    return {"status": "cleared" if existed else "nothing_to_clear", "number": key, "at": now_iso()}