import asyncio
import logging
import os
from datetime import datetime

import database as db
from userbot_manager import get_client, send_message_to_group, load_all_sessions, download_media_from_bot

logger = logging.getLogger(__name__)


# ── SESSION HEALTH MONITOR ────────────────────────────────────────────────────


# ── SESSION HEALTH MONITOR ────────────────────────────────────────────────────

# Lock for scheduler to prevent overlapping runs
scheduler_lock = asyncio.Lock()

async def run_session_monitor():
    """Har 5 daqiqada barcha sessionlarni tekshiradi va xotirani tozalaydi"""
    logger.info("🔍 Session monitor ishga tushdi")
    while True:
        await asyncio.sleep(300)  # 5 daqiqa
        try:
            await check_all_sessions_health()
            await cleanup_inactive_clients()
        except Exception as e:
            logger.error(f"Session monitor error: {e}")


async def cleanup_inactive_clients():
    """Xotira to'lishini oldini olish uchun yaroqsiz clientlarni o'chirish"""
    from userbot_manager import active_clients
    
    # Faol foydalanuvchilar ID sini bazadan olamiz
    active_user_ids = [s["user_id"] for s in db.get_all_active_sessions()]
    
    current_ids = list(active_clients.keys())
    for uid in current_ids:
        if uid not in active_user_ids:
            client = active_clients.pop(uid)
            try:
                await client.disconnect()
                logger.info(f"🗑 Inactive client removed from RAM: {uid}")
            except:
                pass

async def check_all_sessions_health():
    # ... (rest of the health check logic stays same)
    from userbot_manager import active_clients, get_client
    from telethon import TelegramClient, errors
    from telethon.sessions import StringSession
    from config import API_ID, API_HASH

    sessions = db.get_all_active_sessions()
    if not sessions:
        return

    logger.info(f"🔍 {len(sessions)} ta session tekshirilmoqda...")

    for s in sessions:
        user_db_id = s["user_id"]
        telegram_id = s["telegram_id"]
        session_string = s["session_string"]

        # ✅ Adminlarni o'tkazib yuboramiz
        user = db.get_user(telegram_id)
        if user and user["is_admin"]:
            continue

        try:
            client = await get_client(user_db_id, session_string)
            if client is None:
                logger.warning(f"⚠️ Temporary network error/timeout during health check for {user_db_id}")
        except (errors.AuthKeyDuplicatedError, errors.AuthKeyUnregisteredError, errors.AuthKeyInvalidError, errors.SessionExpiredError, errors.UserDeactivatedError) as e:
            logger.error(f"Auth error during health check for {user_db_id}: {e}")
            await _handle_invalid_session(user_db_id, telegram_id)
        except Exception as e:
            logger.error(f"Health check unexpected error for {user_db_id}: {e}")

async def _handle_invalid_session(user_db_id: int, telegram_id: int):
    # ... (handler logic stays same)
    from userbot_manager import active_clients
    from bot import bot

    if user_db_id in active_clients:
        try:
            await active_clients[user_db_id].disconnect()
        except:
            pass
        del active_clients[user_db_id]

    db.invalidate_session(user_db_id)
    db.stop_message(user_db_id)

    try:
        await bot.send_message(
            telegram_id,
            "⚠️ <b>Akkaunt sessiyasi yaroqsiz bo'ldi!</b>\n\n"
            "Botdan chiqib ketilgan yoki sessiya bekor qilingan."
        )
    except: pass


# ── ASOSIY SCHEDULER ──────────────────────────────────────────────────────────

async def run_scheduler():
    """Asosiy scheduler — har 60 soniyada tekshiradi"""
    logger.info("⏰ Scheduler ishga tushdi")
    await load_all_sessions()

    while True:
        try:
            # Overlapping bo'lmasligi uchun Lock ishlatamiz
            if not scheduler_lock.locked():
                async with scheduler_lock:
                    await check_and_send()
        except Exception as e:
            logger.error(f"Scheduler error: {e}")
        await asyncio.sleep(60)


async def check_and_send():
    """Vaqti kelgan xabarlarni yuborish"""
    due_messages = db.get_due_messages()
    if not due_messages:
        return

    # Activity mode yoqilganlarni o'tkazib yuboramiz
    to_process = [m for m in due_messages if not m["send_on_activity"]]
    if not to_process:
        return

    logger.info(f"📨 {len(to_process)} ta xabar navbatda...")
    for msg in to_process:
        # ✅ RACE CONDITION OLDINI OLISH:
        # Xabarni yuborishdan OLDIN vaqtni yangilaymiz.
        # Bu boshqa scheduler tasklari parallel tushib qolsa ham double sending bo'lmasligini ta'minlaydi.
        db.update_message_sent(msg["id"], msg["interval_minutes"])
        await process_message(msg)


async def process_message(msg):
    # (Rest of the logic is same, but db.update_message_sent already called)
    telegram_id = msg["telegram_id"]
    user = db.get_user(telegram_id)
    if not user: return

    session = db.get_session(user["id"])
    if not session: return

    from userbot_manager import active_clients
    from telethon import errors

    client = active_clients.get(user["id"])
    try:
        if not client or not client.is_connected():
            client = await get_client(user["id"], session["session_string"])
    except (errors.AuthKeyDuplicatedError, errors.AuthKeyUnregisteredError, errors.AuthKeyInvalidError, errors.SessionExpiredError, errors.UserDeactivatedError):
        await _handle_invalid_session(user["id"], telegram_id)
        return

    if not client:
        return

    groups = db.get_groups(user["id"])
    if not groups: return

    local_file_path = ""
    if msg["media_file_id"] and msg["media_type"]:
        try:
            from bot import bot as aiogram_bot
            local_file_path = await download_media_from_bot(aiogram_bot, msg["media_file_id"], msg["media_type"])
        except: pass

    for group in groups:
        try:
            success = await send_message_to_group(
                client=client,
                group_id=group["group_id"],
                text=msg["text"] or "",
                media_file_id=msg["media_file_id"] or "",
                media_type=msg["media_type"] or "",
                local_file_path=local_file_path
            )
            db.log_send(user["id"], msg["id"], group["group_id"], "ok" if success else "failed")
            await asyncio.sleep(2) # Flood prevent
        except Exception as e:
            logger.error(f"Send error to {group['group_id']}: {e}")

    if local_file_path and os.path.exists(local_file_path):
        try: os.remove(local_file_path)
        except: pass
