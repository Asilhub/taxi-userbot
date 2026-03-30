import asyncio
import logging
import os
from typing import Optional

from telethon import TelegramClient, errors, events, utils
from telethon.sessions import StringSession

import database as db
from config import API_ID, API_HASH

logger = logging.getLogger(__name__)

# Faol clientlar: {user_db_id: TelegramClient}
active_clients: dict = {}

# Kutayotgan loginlar: {telegram_id: {"client": ..., "phone_code_hash": ...}}
pending_logins: dict = {}

# Xabar hisoblagichlari: {(user_db_id, group_id): current_count}
message_counters: dict = {}


async def get_client(user_db_id: int, session_string: str) -> Optional[TelegramClient]:
    """Mavjud clientni qaytaradi yoki yangi yaratadi"""
    if user_db_id in active_clients:
        client = active_clients[user_db_id]
        try:
            if client.is_connected() and await client.is_user_authorized():
                return client
            await client.connect()
            return client
        except (errors.AuthKeyDuplicatedError, errors.AuthKeyUnregisteredError, errors.AuthKeyInvalidError, errors.SessionExpiredError, errors.UserDeactivatedError) as e:
            try: await client.disconnect()
            except: pass
            del active_clients[user_db_id]
            raise e
        except Exception as e:
            # Temporary error
            logger.error(f"Try existing client connect error for user {user_db_id}: {e}")
            try: await client.disconnect()
            except: pass
            del active_clients[user_db_id]

    client = TelegramClient(
        StringSession(session_string), 
        API_ID, 
        API_HASH,
        device_model="Taksi bot",
        system_version="Android 12",
        app_version="1.36.0",
        flood_sleep_threshold=10 # Flood wait handle
    )
    try:
        await client.connect()
        if not await client.is_user_authorized():
            await client.disconnect()
            raise errors.AuthKeyUnregisteredError()
        active_clients[user_db_id] = client
        # Register activity handler
        client.add_event_handler(activity_handler, events.NewMessage(incoming=True))
        return client
    except (errors.AuthKeyDuplicatedError, errors.AuthKeyUnregisteredError, errors.AuthKeyInvalidError, errors.SessionExpiredError, errors.UserDeactivatedError) as e:
        logger.error(f"Auth error for user {user_db_id}: {e}")
        try: await client.disconnect()
        except: pass
        raise e
    except Exception as e:
        logger.error(f"Client connect error for user {user_db_id}: {e}")
        return None


async def request_code(telegram_id: int, phone: str) -> bool:
    """SMS kod yuborish"""
    try:
        client = TelegramClient(
            StringSession(), 
            API_ID, 
            API_HASH,
            device_model="Taksi bot",
            system_version="Android 12",
            app_version="1.36.0",
            flood_sleep_threshold=0
        )
        await client.connect()
        result = await client.send_code_request(phone)
        pending_logins[telegram_id] = {
            "client": client,
            "phone": phone,
            "phone_code_hash": result.phone_code_hash
        }
        return True
    except errors.PhoneNumberInvalidError:
        logger.error(f"Invalid phone: {phone}")
        return False
    except Exception as e:
        logger.error(f"Request code error: {e}")
        return False


async def verify_code(telegram_id: int, phone: str, code: str) -> str:
    """Kodni tekshirish. Qaytaradi: 'ok', '2fa', 'error'"""
    if telegram_id not in pending_logins:
        return "error"

    login_data = pending_logins[telegram_id]
    client = login_data["client"]
    phone_code_hash = login_data["phone_code_hash"]

    try:
        await client.sign_in(phone=phone, code=code, phone_code_hash=phone_code_hash)
        session_string = client.session.save()

        user = db.get_user(telegram_id)
        if user:
            db.save_session(user["id"], phone, session_string)
            active_clients[user["id"]] = client

        del pending_logins[telegram_id]
        return "ok"

    except errors.SessionPasswordNeededError:
        return "2fa"
    except errors.PhoneCodeInvalidError:
        return "error"
    except Exception as e:
        logger.error(f"Verify code error: {e}")
        return "error"


async def verify_2fa(telegram_id: int, phone: str, password: str) -> bool:
    """2FA parolni tekshirish"""
    if telegram_id not in pending_logins:
        return False

    login_data = pending_logins[telegram_id]
    client = login_data["client"]

    try:
        await client.sign_in(password=password)
        session_string = client.session.save()

        user = db.get_user(telegram_id)
        if user:
            db.save_session(user["id"], phone, session_string)
            active_clients[user["id"]] = client

        del pending_logins[telegram_id]
        return True
    except errors.PasswordHashInvalidError:
        return False
    except Exception as e:
        logger.error(f"2FA error: {e}")
        return False


async def get_group_info(telegram_id: int, link_or_id: str) -> Optional[dict]:
    """Gurux ma'lumotini olish"""
    user = db.get_user(telegram_id)
    if not user:
        return None

    session = db.get_session(user["id"])
    if not session:
        return None

    client = await get_client(user["id"], session["session_string"])
    if not client:
        return None

    try:
        if link_or_id.startswith("https://t.me/"):
            username = link_or_id.split("t.me/")[1].strip("/")
            entity = await client.get_entity(username)
        else:
            entity = await client.get_entity(int(link_or_id))

        return {
            "id": utils.get_peer_id(entity),
            "title": entity.title,
            "username": getattr(entity, "username", "") or ""
        }
    except Exception as e:
        logger.error(f"Get group info error: {e}")
        return None


async def get_all_dialogs(telegram_id: int) -> Optional[list]:
    """Barcha guruhlar va kanallar ro'yxatini olish. 
    Returns: list (success), [] (no groups), None (connection/session error)"""
    user = db.get_user(telegram_id)
    if not user:
        return None

    session = db.get_session(user["id"])
    if not session:
        logger.warning(f"No session for user {telegram_id}")
        return None

    client = await get_client(user["id"], session["session_string"])
    if not client or not await client.is_user_authorized():
        logger.warning(f"Client not authorized for user {telegram_id}")
        return None

    dialogs = []
    try:
        # Top 100 muloqotni olamiz
        async for dialog in client.iter_dialogs(limit=100):
            # Guruhlar yoki Superguruhlar (Channel lekin megagroup)
            if dialog.is_group or (dialog.is_channel and getattr(dialog.entity, 'megagroup', False)):
                dialogs.append({
                    "id": dialog.id,
                    "title": dialog.title,
                    "username": getattr(dialog.entity, "username", "") or ""
                })
        
        logger.info(f"Fetched {len(dialogs)} groups for user {telegram_id}")
        return dialogs
    except Exception as e:
        logger.error(f"Get all dialogs error for user {telegram_id}: {e}")
        return []


async def send_message_to_group(client: TelegramClient, group_id: int,
                                 text: str, media_file_id: str = "",
                                 media_type: str = "",
                                 local_file_path: str = "") -> bool:
    """Guruxga xabar yuborish — matn va media bilan"""
    try:
        if local_file_path and media_type:
            # Local faylni userbot orqali yuborish
            caption = text if text else None
            await client.send_file(group_id, local_file_path, caption=caption)
        elif text:
            await client.send_message(group_id, text)
        else:
            logger.warning(f"No content to send to group {group_id}")
            return False
        return True
    except errors.FloodWaitError as e:
        logger.warning(f"Flood wait for {e.seconds}s - Skipping group {group_id}")
        return False
    except (errors.ChatWriteForbiddenError, errors.UserBannedInChannelError):
        logger.warning(f"Cannot write to group {group_id}")
        return False
    except ValueError as e:
        if "Could not find the input entity" in str(e):
            logger.info(f"Resolving entity for group {group_id}")
            try:
                # Entityni topishga harakat qilish
                entity = await client.get_entity(group_id)
                # Qayta yuborish (bir marta)
                if local_file_path and media_type:
                    await client.send_file(entity, local_file_path, caption=text)
                else:
                    await client.send_message(entity, text)
                return True
            except Exception as e2:
                logger.error(f"Failed to resolve and send to {group_id}: {e2}")
                return False
        logger.error(f"Value error for {group_id}: {e}")
        return False
    except Exception as e:
        logger.error(f"Send message error to {group_id}: {e}")
        return False


async def download_media_from_bot(bot_instance, file_id: str, media_type: str) -> Optional[str]:
    """Bot API orqali media faylni yuklab olish"""
    try:
        import tempfile
        file = await bot_instance.get_file(file_id)
        ext_map = {"photo": "jpg", "video": "mp4", "document": "bin"}
        ext = ext_map.get(media_type, "bin")
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}")
        await bot_instance.download_file(file.file_path, destination=tmp.name)
        return tmp.name
    except Exception as e:
        logger.error(f"Download media error: {e}")
        return None


async def load_all_sessions():
    """Serverda ishga tushganda barcha sessionlarni yuklash"""
    sessions = db.get_all_active_sessions()
    loaded = 0
    for s in sessions:
        try:
            client = TelegramClient(
                StringSession(s["session_string"]), 
                API_ID, 
                API_HASH,
                device_model="Taksi bot",
                system_version="Android 12",
                app_version="1.36.0",
                flood_sleep_threshold=0
            )
            await client.connect()
            if await client.is_user_authorized():
                active_clients[s["user_id"]] = client
                # Register activity handler
                client.add_event_handler(activity_handler, events.NewMessage(incoming=True))
                loaded += 1
            else:
                logger.warning(f"Session expired for user_id={s['user_id']}")
        except Exception as e:
            logger.error(f"Load session error: {e}")

    logger.info(f"✅ {loaded} ta session yuklandi")
    return loaded


async def activity_handler(event):
    """Yangi xabarlarni eshitish va javob qaytarish (Reply Mode)"""
    if not event.is_group:
        return

    # Clientni va foydalanuvchini aniqlash
    client = event.client
    user_db_id = None
    for uid, cl in active_clients.items():
        if cl == client:
            user_db_id = uid
            break
    
    if user_db_id is None:
        return

    # Foydalanuvchi xabari va guruhlarini tekshirish
    msg = db.get_message(user_db_id)
    if not msg or not msg["is_active"] or not msg["send_on_activity"]:
        return

    # Guruh bizga tegishlimi?
    groups = db.get_groups(user_db_id)
    group_ids = [g["group_id"] for g in groups]
    if event.chat_id not in group_ids:
        return

    # Count logic
    counter_key = (user_db_id, event.chat_id)
    current_count = message_counters.get(counter_key, 0) + 1
    message_counters[counter_key] = current_count
    
    threshold = msg["msg_count_threshold"] if "msg_count_threshold" in msg.keys() else 1
    if current_count < threshold:
        return
    
    # Xabar yuborish ga ruxsat bo'ldi - hisoblagichni nolga tushiramiz
    message_counters[counter_key] = 0
    
    # Xabar yuborish
    try:
        from userbot_manager import send_message_to_group, download_media_from_bot
        from bot import bot as aiogram_bot
        
        local_file_path = ""
        if msg["media_file_id"] and msg["media_type"]:
            local_file_path = await download_media_from_bot(aiogram_bot, msg["media_file_id"], msg["media_type"])

        success = await send_message_to_group(
            client=client,
            group_id=event.chat_id,
            text=msg["text"] or "",
            media_file_id=msg["media_file_id"] or "",
            media_type=msg["media_type"] or "",
            local_file_path=local_file_path
        )

        if success:
            db.update_message_sent(msg["id"], msg["interval_minutes"])
            db.log_send(user_db_id, msg["id"], event.chat_id, "activity_ok")
            logger.info(f"✅ Activity Reply: user {user_db_id} to group {event.chat_id}")

        if local_file_path and os.path.exists(local_file_path):
            os.remove(local_file_path)

    except errors.FloodWaitError as e:
        logger.warning(f"Flood wait for {e.seconds}s on activity handler - Skipping")
        return
    except Exception as e:
        logger.error(f"Activity handler error: {e}")


async def disconnect_all():
    """Barcha ulanishlarni yopish"""
    for user_id, client in active_clients.items():
        try:
            await client.remove_event_handler(activity_handler)
            await client.disconnect()
        except:
            pass
    active_clients.clear()
    logger.info("Barcha ulanishlar yopildi")
