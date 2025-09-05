# api.py
# Telegram OTP + full message capture API (Render-ready, no env vars)

from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse
from telethon import TelegramClient, events
import re
from datetime import datetime, timezone

# ---------- EDIT THESE TWO ONLY ----------
API_ID = 13462172                 # <- your app id (integer, from my.telegram.org)
API_HASH = "61e3e4a3c4d1a6dd220d8771487ba691"    # <- your app hash (string)
SESSION_BASENAME = "+917897464176"   # <- EXACT basename of your .session file (without .session)
# ----------------------------------------

app = FastAPI(title="Telegram OTP & Message API", version="1.1.0")

# Stores latest OTPs per number
otp_store = {}

# Stores all incoming messages per sender
messages_store = {}  # { sender_id: [ {text, sender_username, at}, ... ] }

client = TelegramClient(SESSION_BASENAME, API_ID, API_HASH)

def now_iso():
    return datetime.now(timezone.utc).isoformat()

def normalize_query_number(n: str) -> str:
    n = n.strip()
    if not n.startswith("+"):
        n = "+" + n
    return n

@app.on_event("startup")
async def on_startup():
    # Start client (connect + login with existing session)
    await client.start()

    if not await client.is_user_authorized():
        raise RuntimeError(
            "Session is not authorized. Generate a valid .session locally and include it in the repo."
        )

    me = await client.get_me()
    my_phone = getattr(me, "phone", None)
    print(f"✅ Telegram client connected as {me.first_name or me.username} (phone: +{my_phone})")

    # Capture OTPs from Telegram service (777000)
    @client.on(events.NewMessage(incoming=True, from_users=777000))
    async def otp_handler(event):
        text = event.raw_text or ""
        m = re.search(r"\b(\d{5,6})\b", text)
        code = m.group(1) if m else None

        phone_key = normalize_query_number("+" + str(my_phone))
        otp_store[phone_key] = {
            "otp": code or "",
            "text": text,
            "from": 777000,
            "at": now_iso(),
        }
        print(f"📩 OTP captured for {phone_key}: {otp_store[phone_key]}")

    # Capture all incoming messages from anyone
    @client.on(events.NewMessage(incoming=True))
    async def message_handler(event):
        sender = await event.get_sender()
        sender_id = sender.id
        sender_username = getattr(sender, "username", "")
        text = event.raw_text or ""
        date = event.date.isoformat()

        if sender_id not in messages_store:
            messages_store[sender_id] = []

        messages_store[sender_id].append({
            "text": text,
            "sender_username": sender_username,
            "at": date
        })

        print(f"📩 Message captured from {sender_id} (@{sender_username}): {text}")

# --- API Endpoints ---

@app.get("/", tags=["health"])
async def health():
    return {"status": "ok", "service": "Telegram OTP & Message API", "at": now_iso()}

@app.get("/get-otp", tags=["otp"])
async def get_otp(number: str = Query(..., description="Phone number with or without +")):
    key = normalize_query_number(number)
    data = otp_store.get(key)
    if not data:
        return JSONResponse({"status": "waiting", "number": key, "at": now_iso()})
    return JSONResponse({"status": "success", "number": key, **data})

@app.get("/clear-otp", tags=["otp"])
async def clear_otp(number: str = Query(...)):
    key = normalize_query_number(number)
    existed = key in otp_store
    if existed:
        del otp_store[key]
    return {"status": "cleared" if existed else "nothing_to_clear", "number": key, "at": now_iso()}

@app.get("/get-messages", tags=["messages"])
async def get_messages(sender_id: int = Query(..., description="Telegram sender ID")):
    data = messages_store.get(sender_id)
    if not data:
        return JSONResponse({"status": "waiting", "sender_id": sender_id, "at": now_iso()})
    return JSONResponse({"status": "success", "sender_id": sender_id, "messages": data})

@app.get("/get-all-messages", tags=["messages"])
async def get_all_messages():
    return JSONResponse({"status": "success", "all_messages": messages_store, "at": now_iso()})