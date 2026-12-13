"""AWS Lambda version of the expense bot (Telegram webhook).

Telegram -> Lambda Function URL -> this handler:
  1. verifies the Telegram secret header and your user ID
  2. asks Gemini to extract item / category / amount
  3. works out the date and tab in plain Python
  4. appends the row to Google Sheets and replies with an Undo button

All settings come from Lambda environment variables (see README).
"""
import os
import re
import json
import base64
import datetime
from zoneinfo import ZoneInfo

import gspread
import requests

# ---------- Configuration (Lambda environment variables) ----------
BOT_TOKEN = os.environ["BOT_TOKEN"]
ALLOWED_USER_ID = int(os.environ["ALLOWED_USER_ID"])
SHEET_ID = os.environ["SHEET_ID"]
WEBHOOK_SECRET = os.environ["WEBHOOK_SECRET"]
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")  # model names change; check Google AI Studio

APP_TZ = ZoneInfo(os.environ.get("APP_TZ", "Asia/Kolkata"))  # Lambda runs in UTC; this fixes "today"

CREDS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "creds.json")

DAILY_TAB = os.environ.get("DAILY_TAB", "Daily Expenses")
BASE_YEAR = int(os.environ.get("BASE_YEAR", datetime.datetime.now(APP_TZ).year))
MONTH_TAB_FORMAT = os.environ.get("MONTH_TAB_FORMAT", "%b")
MONTH_TAB_FORMAT_OTHER_YEAR = os.environ.get("MONTH_TAB_FORMAT_OTHER_YEAR", "%b %Y")


def _cols(name, default):
    return [c.strip() for c in os.environ.get(name, default).split(",")]


DAILY_COLS = _cols("DAILY_COLS", "Date,Item,Category,Amount")
MONTHLY_COLS = _cols("MONTHLY_COLS", "Date,Item,Category,Amount")

SYSTEM = """You log expenses from a short message.
"kind": "daily" for everyday purchases (food, shopping, online orders,
transport), or "monthly" for rent, bills, EMI, construction, investments.
Extract:
- item: what the money was for, in a few words, no numbers or date words (e.g. "books")
- paid_to: the person or shop that was paid, or "" if none (e.g. "Vihaa")
- payment_mode: how it was paid: PhonePe, GPay, Paytm, UPI, Card or Cash, or "" if not stated
- category
- amount (number)
Reply ONLY with JSON: {"kind": "...", "item": "...", "paid_to": "...",
"payment_mode": "...", "category": "...", "amount": 0}"""

TG_API = f"https://api.telegram.org/bot{BOT_TOKEN}"
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday",
            "friday", "saturday", "sunday"]

# Kept between invocations while the container is warm
_sheet = None
_seen_updates = set()


# ---------- Helpers ----------
def get_sheet():
    global _sheet
    if _sheet is None:
        _sheet = gspread.service_account(filename=CREDS).open_by_key(SHEET_ID)
    return _sheet


def norm(s):
    return " ".join(s.lower().split())


def today_local():
    return datetime.datetime.now(APP_TZ).date()


def month_tab(d):
    fmt = MONTH_TAB_FORMAT if d.year == BASE_YEAR else MONTH_TAB_FORMAT_OTHER_YEAR
    return d.strftime(fmt)


def get_date(msg):
    """Work out the expense date from the message. Never asks the model."""
    today = today_local()
    m = msg.lower()
    if "day before yesterday" in m:
        return today - datetime.timedelta(days=2)
    if "yesterday" in m:
        return today - datetime.timedelta(days=1)
    ago = re.search(r"\b(\d+)\s*days?\s*ago\b", m)
    if ago:
        return today - datetime.timedelta(days=int(ago.group(1)))
    for i, name in enumerate(WEEKDAYS):
        if re.search(rf"\b{name}\b", m):
            back = (today.weekday() - i) % 7 or 7
            return today - datetime.timedelta(days=back)
    iso = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", m)
    if iso:
        return datetime.date(*map(int, iso.groups()))
    dm = re.search(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b", m)  # day/month[/year]
    if dm:
        day, month, year = dm.groups()
        year = int(year) if year else today.year
        if year < 100:
            year += 2000
        return datetime.date(year, int(month), int(day))
    return today


DATE_WORDS = (r"\b(today|yesterday|day before yesterday|\d+\s*days?\s*ago|last|on|"
              + "|".join(WEEKDAYS) + r")\b")


def clean_item(item):
    item = re.sub(r"\d{1,4}[/-]\d{1,2}([/-]\d{2,4})?", "", item)
    item = re.sub(DATE_WORDS, "", item, flags=re.I)
    item = re.sub(r"\b\d+(\.\d+)?\b", "", item)
    return " ".join(item.split())


def details(v):
    """Extra line for the Telegram reply: payment mode and who was paid."""
    bits = [v.get("Payment Mode"), f"to {v['Paid To']}" if v.get("Paid To") else ""]
    bits = [b for b in bits if b]
    return ("\n" + " · ".join(bits)) if bits else ""


def parse(msg):
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent",
        headers={"x-goog-api-key": GEMINI_API_KEY, "Content-Type": "application/json"},
        json={
            "systemInstruction": {"parts": [{"text": SYSTEM}]},
            "contents": [{"role": "user", "parts": [{"text": msg}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        },
        timeout=20,
    )
    r.raise_for_status()
    text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(text)


def save(msg):
    d = parse(msg)
    amount = float(d.get("amount") or 0)
    if amount <= 0:
        raise ValueError("I couldn't find an amount in that message.")

    date = get_date(msg)

    if d.get("kind") == "daily":
        wanted, cols = DAILY_TAB, DAILY_COLS
    else:
        wanted, cols = month_tab(date), MONTHLY_COLS

    tabs = {norm(ws.title): ws for ws in get_sheet().worksheets()}
    ws = tabs.get(norm(wanted))
    if ws is None:
        raise ValueError(f"No tab named '{wanted}' in the sheet.")

    values = {
        "Date": date.isoformat(),
        "Item": clean_item(d.get("item", "")),
        "Category": d.get("category", ""),
        "Amount": amount,
        "Paid To": (d.get("paid_to") or "").strip(),
        "Payment Mode": (d.get("payment_mode") or "").strip(),
        "Notes": msg.strip(),            # your original message, so nothing is lost
    }
    row = [values.get(c, "") for c in cols]
    resp = ws.append_row(row, value_input_option="USER_ENTERED")
    row_num = int(re.search(r"!\D*(\d+)", resp["updates"]["updatedRange"]).group(1))
    return ws.title, values, row_num


def undo(tab, row_num):
    ws = get_sheet().worksheet(tab)
    ws.delete_rows(row_num)


# ---------- Telegram helpers ----------
def tg(method, **payload):
    r = requests.post(f"{TG_API}/{method}", json=payload, timeout=10)
    if not r.ok:
        print("Telegram error:", method, r.status_code, r.text[:300])
    return r


def handle_message(message):
    if message.get("from", {}).get("id") != ALLOWED_USER_ID:
        return
    chat_id = message["chat"]["id"]
    text = (message.get("text") or "").strip()
    if not text:
        return
    if text.startswith("/start"):
        tg("sendMessage", chat_id=chat_id,
           text="Send an expense like: swiggy 450 food\nOr: petrol 200 yesterday")
        return
    try:
        tab, v, n = save(text)
        tg("sendMessage", chat_id=chat_id,
           text=(f"✅ {tab}: {v['Date']} · {v['Item']} · {v['Category']} · {v['Amount']}"
                 + details(v)),
           reply_markup={"inline_keyboard": [[
               {"text": "↩️ Undo", "callback_data": f"undo|{tab}|{n}"}]]})
    except Exception as e:
        print("save failed:", repr(e))
        tg("sendMessage", chat_id=chat_id, text=f"⚠️ {e}")


def handle_callback(cb):
    if cb.get("from", {}).get("id") != ALLOWED_USER_ID:
        return
    tg("answerCallbackQuery", callback_query_id=cb["id"])
    msg = cb.get("message") or {}
    chat_id, message_id = msg["chat"]["id"], msg["message_id"]
    try:
        _, tab, n = cb["data"].split("|")
        undo(tab, int(n))
        tg("editMessageText", chat_id=chat_id, message_id=message_id, text="↩️ Removed.")
    except Exception as e:
        print("undo failed:", repr(e))
        tg("editMessageText", chat_id=chat_id, message_id=message_id,
           text=f"⚠️ Undo failed: {e}")


# ---------- Lambda entry point ----------
def lambda_handler(event, context):
    ok = {"statusCode": 200, "body": "ok"}

    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    if headers.get("x-telegram-bot-api-secret-token") != WEBHOOK_SECRET:
        print("rejected: secret header missing or wrong")
        return {"statusCode": 403, "body": "forbidden"}

    body = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode("utf-8")
    update = json.loads(body)

    # Telegram retries if it doesn't get a 200; skip duplicates seen by this container
    uid = update.get("update_id")
    if uid in _seen_updates:
        return ok
    _seen_updates.add(uid)
    if len(_seen_updates) > 500:
        _seen_updates.clear()

    try:
        if "message" in update:
            handle_message(update["message"])
        elif "callback_query" in update:
            handle_callback(update["callback_query"])
    except Exception as e:
        print("unhandled error:", repr(e))
    return ok  # always 200 so Telegram doesn't re-send and create duplicate rows