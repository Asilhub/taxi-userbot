import os
from dotenv import load_dotenv
load_dotenv()

# ── BOT SOZLAMALARI ───────────────────────────────────
# BotFather dan oling: @BotFather -> /newbot
BOT_TOKEN = os.getenv("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")

# my.telegram.org dan oling
API_ID = int(os.getenv("API_ID", "12345678"))
API_HASH = os.getenv("API_HASH", "your_api_hash_here")

# Sizning Telegram ID ingiz (https://t.me/userinfobot dan oling)
ADMIN_IDS = [
    int(x) for x in os.getenv("ADMIN_IDS", "123456789").split(",")
]


# ── TO'LOV ────────────────────────────────────────────
# Oylik narx (so'mda)
PRICE_PER_MONTH = int(os.getenv("PRICE_PER_MONTH", "15000"))
