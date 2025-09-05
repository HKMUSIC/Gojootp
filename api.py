# api_multi.py
# Telegram OTP + message capture API (multi-session)

from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse
from telethon import TelegramClient, events
import re, os
from datetime import datetime, timezone
import asyncio

# ---------- CONFIG ----------
API_ID = 13462172
API_HASH = "61e3e4a3c4d1a6dd220d8771487ba691"
SESSIONS_DIR = "sessions"   # put all your .session files here
# ----------------------------

app = FastAPI(title="Telegram OTP & Message API (Multi-Session)", version="2.1.0")

otp_store = {}       # { "+number": {otp, text, at} }
messages_store = {}  # { sender_id: [ {...}, ... ] }
clients = []         # all running TelegramClient objects
loaded_sessions = set()

def now_iso():
    return datetime.now(timezone.utc).isoformat()

def normalize_query_number(n: str) -> str:
    n = n.strip()
    if not n.startswith("+"):
        n = "+" + n
    return n

async def init_clients():
    """Load all .session files and start new clients (skip already loaded)"""
    files = [f for f in os.listdir(SESSIONS_DIR) if f.endswith(".session")]
    if not files:
        print("⚠️ No session files found in 'sessions/' folder.")

    new_loaded = 0
    for f in files:
        if f in loaded_sessions:
            continue  # already active

        session_path = os.path.join(SESSIONS_DIR, f)
        basename = os.path.splitext(f)[0]
        client = TelegramClient(session_path, API_ID, API_HASH)

        try:
            await client.start()
        except Exception as e:
            print(f"❌ Failed to start {basename}: {e}")
            continue

        if not await client.is_user_authorized():
            print(f"❌ Not authorized: {basename}")
            continue

        me = await client.get_me()
        phone = "+" + str(me.phone) if me.phone else basename
        print(f"✅ Loaded session: {phone} ({me.first_name or me.username})")

        # --- OTP handler ---
        @client.on(events.NewMessage(incoming=True, from_users=777000))
        async def otp_handler(event, phone_key=phone):
            text = event.raw_text or ""
            m = re.search(r"\b(\d{5,6})\b", text)
            code = m.group(1) if m else None

            otp_store[phone_key] = {
                "otp": code or "",
                "text": text,
                "from": 777000,
                "at": now_iso(),
            }
            print(f"📩 OTP captured for {phone_key}: {otp_store[phone_key]}")

        # --- Message handler ---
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
                "at": date,
                "to": phone  # which account received it
            })

            print(f"📩 Message for {phone} from {sender_id} (@{sender_username}): {text}")

        clients.append(client)
        loaded_sessions.add(f)
        new_loaded += 1

    return new_loaded

@app.on_event("startup")
async def on_startup():
    count = await init_clients()
    print(f"🚀 Started with {len(clients)} sessions ({count} just loaded).")

# --- API Endpoints ---
@app.get("/")
async def health():
    return {"status": "ok", "sessions": len(clients), "at": now_iso()}

@app.get("/reload-sessions")
async def reload_sessions():
    """Manually reload new sessions from folder"""
    new_loaded = await init_clients()
    return {
        "status": "reloaded",
        "new_sessions": new_loaded,
        "total_sessions": len(clients),
        "at": now_iso()
    }

@app.get("/get-otp")
async def get_otp(number: str = Query(...)):
    key = normalize_query_number(number)
    data = otp_store.get(key)
    if not data:
        return JSONResponse({"status": "waiting", "number": key, "at": now_iso()})
    return {"status": "success", "number": key, **data}

@app.get("/clear-otp")
async def clear_otp(number: str = Query(...)):
    key = normalize_query_number(number)
    existed = otp_store.pop(key, None)
    return {"status": "cleared" if existed else "nothing_to_clear", "number": key, "at": now_iso()}

@app.get("/get-messages")
async def get_messages(sender_id: int = Query(...)):
    data = messages_store.get(sender_id)
    if not data:
        return JSONResponse({"status": "waiting", "sender_id": sender_id, "at": now_iso()})
    return {"status": "success", "sender_id": sender_id, "messages": data}

@app.get("/get-all-messages")
async def get_all_messages():
    return {"status": "success", "all_messages": messages_store, "at": now_iso()}