import asyncio
import logging
import os
from datetime import datetime

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup,
    KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove
)

import database as db
from config import BOT_TOKEN, ADMIN_IDS, PRICE_PER_MONTH

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

from aiogram.fsm.storage.memory import MemoryStorage
from sqlite_fsm import SQLiteStorage

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=SQLiteStorage("fsm_states.db"))
router = Router()
dp.include_router(router)

# ── FSM STATES ────────────────────────────────────────
class LoginStates(StatesGroup):
    waiting_phone = State()
    waiting_code = State()
    waiting_password = State()

class MessageStates(StatesGroup):
    waiting_content = State()
    waiting_mode = State()
    waiting_interval = State()
    waiting_count = State()

class AdminStates(StatesGroup):
    waiting_user_id = State()
    waiting_months = State()
    broadcast_text = State()

# ── KEYBOARDS ─────────────────────────────────────────
def main_menu(user_id, is_subscribed=False):
    """Asosiy menyu - sessiya holatiga qarab tugmalar o'zgaradi"""
    user = db.get_user(user_id)
    session = db.get_session(user["id"]) if user else None
    
    if is_subscribed:
        row1 = []
        if not session:
            row1.append(KeyboardButton(text="📱 Akkaunt ulash"))
        row1.append(KeyboardButton(text="👥 Guruxlar"))
        
        buttons = [
            row1,
            [KeyboardButton(text="✉️ Xabar sozlash"), KeyboardButton(text="📊 Statistika")],
            [KeyboardButton(text="▶️ Boshlash"), KeyboardButton(text="⏹ To'xtatish")],
        ]
    else:
        buttons = [
            [KeyboardButton(text="💳 Obuna olish")],
            [KeyboardButton(text="📞 Bog'lanish")]
        ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)

def admin_menu():
    buttons = [
        [KeyboardButton(text="👥 Barcha foydalanuvchilar"), KeyboardButton(text="📊 Umumiy statistika")],
        [KeyboardButton(text="➕ Obuna berish"), KeyboardButton(text="📢 Hammaga xabar")],
        [KeyboardButton(text="🔙 Asosiy menyu")]
    ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)

def inline_groups(groups, user_id):
    buttons = []
    for g in groups:
        buttons.append([
            InlineKeyboardButton(text=f"✅ {g['group_title']}", callback_data=f"grp_info_{g['id']}"),
            InlineKeyboardButton(text="🗑", callback_data=f"grp_del_{g['id']}")
        ])
    buttons.append([InlineKeyboardButton(text="➕ Gurux qo'shish", callback_data="grp_add")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# ── HELPERS ───────────────────────────────────────────
def check_sub(user_id):
    if check_admin(user_id):
        return True
    return db.is_subscribed(user_id)

def check_admin(user_id):
    """Admin tekshiruvi: config YOKI bazadan — ikki qatlam himoya"""
    if user_id in ADMIN_IDS:
        return True
    u = db.get_user(user_id)
    return bool(u and u["is_admin"])

async def notify_admin(text):
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(admin_id, text)
        except:
            pass

# ── START ─────────────────────────────────────────────
@router.message(CommandStart())
async def cmd_start(message: Message):
    user = message.from_user
    db.create_user(user.id, user.username or "", user.full_name or "")

    # Admin ekanligini AVVAL belgilaymiz, KEYIN bazadan o'qiymiz
    if user.id in ADMIN_IDS:
        db.set_admin(user.id)

    # Bazadan YANGILANGAN holda o'qiymiz
    u = db.get_user(user.id)

    # Admin tekshiruvi: bazadagi is_admin YOKI config dagi ADMIN_IDS
    is_admin = (u and u["is_admin"]) or (user.id in ADMIN_IDS)

    if is_admin:
        await message.answer(
            f"👋 Salom Admin!\n\n"
            f"🤖 Haydovchi Userbot tizimiga xush kelibsiz.",
            reply_markup=admin_menu()
        )
    else:
        # Obunani tekshiramiz
        has_sub = check_sub(user.id)
        await message.answer(
            f"👋 Salom, {user.first_name}!\n\n"
            f"🚕 Haydovchi Userbot tizimiga xush kelibsiz.\n\n"
            f"Quyidagi menyudan foydalaning:",
            reply_markup=main_menu(user.id, has_sub)
        )

# ── OBUNA ─────────────────────────────────────────────
@router.message(F.text == "💳 Obuna olish")
async def subscription_info(message: Message):
    await message.answer(
        f"💳 <b>Obuna narxlari:</b>\n\n"
        f"• 1 oy — <b>{PRICE_PER_MONTH:,} so'm</b>\n"
        f"• 3 oy — <b>{int(PRICE_PER_MONTH * 2.7):,} so'm</b> (10% chegirma)\n"
        f"• 6 oy — <b>{int(PRICE_PER_MONTH * 5.1):,} so'm</b> (15% chegirma)\n\n"
        f"💬 To'lov qilish uchun admin bilan bog'laning:\n"
        f"👤 @yozuras\n\n"
        f"To'lovdan so'ng admin obunangizni faollashtiradi.",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📩 Adminга yozish", url="https://t.me/yozuras")]
        ])
    )

@router.message(F.text == "📞 Bog'lanish")
async def contact_admin(message: Message):
    await message.answer(
        "📞 <b>Admin bilan bog'lanish:</b>\n\n"
        "👤 @yozuras\n\n"
        "Istalgan savol uchun murojaat qiling.",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📩 Adminга yozish", url="https://t.me/yozuras")]
        ])
    )

# ── AKKAUNT ULASH ─────────────────────────────────────
@router.message(F.text == "📱 Akkaunt ulash")
async def connect_account(message: Message, state: FSMContext):
    if not check_sub(message.from_user.id):
        await message.answer("❌ Obuna kerak! /start")
        return

    session = db.get_session(db.get_user(message.from_user.id)["id"])
    if session:
        await message.answer(
            f"✅ Akkaunt ulangan: <b>{session['phone']}</b>\n\n"
            f"Yangi akkaunt ulashni xohlaysizmi?",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔄 Yangi akkaunt", callback_data="new_account")],
                [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel")]
            ])
        )
    else:
        await message.answer(
            "📱 Telegram raqamingizni yuboring:\n\n"
            "Misol: <code>+998901234567</code>",
            parse_mode="HTML",
            reply_markup=ReplyKeyboardRemove()
        )
        await state.set_state(LoginStates.waiting_phone)

@router.callback_query(F.data == "new_account")
async def new_account_cb(cb: CallbackQuery, state: FSMContext):
    await cb.message.answer(
        "📱 Yangi raqamni yuboring:\n\nMisol: <code>+998901234567</code>",
        parse_mode="HTML",
        reply_markup=ReplyKeyboardRemove()
    )
    await state.set_state(LoginStates.waiting_phone)
    await cb.answer()

@router.message(LoginStates.waiting_phone)
async def process_phone(message: Message, state: FSMContext):
    phone = message.text.strip() if message.text else ""
    if not phone.startswith("+"):
        await message.answer(
            "⚠️ <b>Akkauntingizdan chiqib ketilgani sababli qayta ulash kerak.</b>\n\n"
            "Telegram raqamingizni <b>+ bilan</b> kiriting:\n"
            "Misol: <code>+998901234567</code>",
            parse_mode="HTML"
        )
        return

    await state.update_data(phone=phone)

    # Userbot ga signal yuborish
    try:
        from userbot_manager import request_code
        success = await request_code(message.from_user.id, phone)
        if success:
            await message.answer(
                f"📨 <b>{phone}</b> raqamiga Telegram orqali kod yuborildi.\n\n"
                f"🔐 <b>Kodni qanday kiriting:</b>\n"
                f"Telegram ilovasida sizga kelgan xabardan kodni\n"
                f"<b>aynan shunday ko'chirib yozing</b> (* bilan):\n\n"
                f"<code>1*2*3*4*5</code>\n\n"
                f"⚠️ Faqat raqam (<code>12345</code>) emas, * bilan yozing!",
                parse_mode="HTML"
            )
            await state.set_state(LoginStates.waiting_code)
        else:
            await message.answer("❌ Xatolik. Raqamni tekshirib qayta urinib ko'ring.")
    except Exception as e:
        logger.error(f"Phone error: {e}")
        await message.answer("❌ Serverda xatolik. Admin bilan bog'laning.")
        await state.clear()

@router.message(LoginStates.waiting_code)
async def process_code(message: Message, state: FSMContext):
    raw = message.text.strip() if message.text else ""

    # Faqat raqam va * bo'lmasa rad etamiz
    code = "".join(filter(str.isdigit, raw))
    if len(code) < 5:
        await message.answer(
            "❌ <b>Noto'g'ri format!</b>\n\n"
            "Telegram ilovasidan kelgan kodni * bilan ko'chirib yozing:\n"
            "<code>1*2*3*4*5</code>",
            parse_mode="HTML"
        )
        return

    data = await state.get_data()
    phone = data.get("phone")

    try:
        from userbot_manager import verify_code
        result = await verify_code(message.from_user.id, phone, code)

        if result == "ok":
            user = db.get_user(message.from_user.id)
            await message.answer(
                "✅ <b>Akkaunt muvaffaqiyatli ulandi!</b>\n\n"
                "Endi guruxlarni qo'shing va xabar sozlang.",
                parse_mode="HTML",
                reply_markup=main_menu(message.from_user.id, True)
            )
            await state.clear()
        elif result == "2fa":
            await message.answer(
                "🔐 Ikki bosqichli tasdiqlash yoqilgan.\n"
                "Parolni kiriting:"
            )
            await state.set_state(LoginStates.waiting_password)
        else:
            await message.answer("❌ Noto'g'ri kod. Qayta urinib ko'ring:")
    except Exception as e:
        logger.error(f"Code error: {e}")
        await message.answer("❌ Xatolik yuz berdi.")
        await state.clear()

@router.message(LoginStates.waiting_password)
async def process_password(message: Message, state: FSMContext):
    password = message.text.strip()
    data = await state.get_data()
    phone = data.get("phone")

    try:
        from userbot_manager import verify_2fa
        success = await verify_2fa(message.from_user.id, phone, password)
        if success:
            await message.answer(
                "✅ <b>Akkaunt ulandi!</b>",
                parse_mode="HTML",
                reply_markup=main_menu(message.from_user.id, True)
            )
        else:
            await message.answer("❌ Noto'g'ri parol.")
        await state.clear()
    except Exception as e:
        logger.error(f"2FA error: {e}")
        await message.answer("❌ Xatolik.")
        await state.clear()

# ── GURUXLAR ──────────────────────────────────────────
@router.message(F.text == "👥 Guruxlar")
async def show_groups(message: Message, user_tg_id: int = None):
    uid = user_tg_id or message.from_user.id
    if not check_sub(uid):
        await message.answer("❌ Obuna kerak!")
        return

    user = db.get_user(message.from_user.id)
    groups = db.get_groups(user["id"])

    if not groups:
        await message.answer(
            "📋 Guruxlar yo'q.\n\n"
            "Gurux qo'shish uchun:\n"
            "1️⃣ Botni guruxga admin qiling\n"
            "2️⃣ Gurux linkini yuboring",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="➕ Gurux qo'shish", callback_data="grp_add")]
            ])
        )
    else:
        text = f"👥 <b>Guruxlaringiz ({len(groups)} ta):</b>\n\n"
        for g in groups:
            text += f"• {g['group_title']}\n"
        await message.answer(
            text,
            parse_mode="HTML",
            reply_markup=inline_groups(groups, user["id"])
        )

@router.callback_query(F.data == "grp_add")
async def add_group_cb(cb: CallbackQuery, state: FSMContext):
    await cb.answer("Guruhlar yuklanmoqda...")
    from userbot_manager import get_all_dialogs
    
    dialogs = await get_all_dialogs(cb.from_user.id)
    
    if dialogs is None:
        await cb.message.answer(
            "❌ <b>Akkaunt ulanmagan yoki sessiya muddati tugagan!</b>\n\n"
            "Guruhlarni ko'rish uchun avval akkauntingizni qayta ulang.\n"
            "🏠 Asosiy menyuga qayting va raqamni kiriting.",
            parse_mode="HTML"
        )
    elif not dialogs:
        await cb.message.answer(
            "➕ <b>Mavjud guruhlar topilmadi.</b>\n\n"
            "Guruhni qo'lda qo'shish uchun linkini yuboring:\n"
            "<code>https://t.me/gurux_nomi</code>\n"
            "yoki gurux ID sini yuboring:\n"
            "-100...",
            parse_mode="HTML"
        )
    else:
        buttons = []
        # Faqat 20 tasini ko'rsatamiz
        for d in dialogs[:20]:
            buttons.append([
                InlineKeyboardButton(text=d['title'], callback_data=f"sel_grp_{d['id']}")
            ])
        
        buttons.append([InlineKeyboardButton(text="⌨️ Qo'lda kiritish (link/ID)", callback_data="grp_manual")])
        buttons.append([InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel")])
        
        await cb.message.answer(
            "👥 <b>Qaysi guruhni qo'shmoqchisiz?</b>\n\n"
            "Akkauntingizdagi oxirgi muloqotlar ro'yxati:\n"
            "<i>(Agar kerakli guruh bo'lmasa, uni linkini yuboring)</i>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
        )
    
    await state.update_data(action="add_group")

@router.callback_query(F.data == "grp_manual")
async def add_group_manual_cb(cb: CallbackQuery, state: FSMContext):
    await cb.message.answer(
        "➕ Guruh linkini yoki ID sini yuboring:\n\n"
        "Masalan: <code>https://t.me/gurux_nomi</code>",
        parse_mode="HTML"
    )
    await state.update_data(action="add_group")
    await cb.answer()

@router.callback_query(F.data.startswith("sel_grp_"))
async def process_group_selection(cb: CallbackQuery, state: FSMContext):
    try:
        group_id = int(cb.data.split("_")[2])
    except:
        await cb.answer("❌ ID xatosi")
        return

    user = db.get_user(cb.from_user.id)
    if not user: return
    
    from userbot_manager import get_group_info
    info = await get_group_info(cb.from_user.id, str(group_id))
    
    if info:
        db.add_group(user["id"], info["id"], info["title"], info.get("username", ""))
        await cb.message.answer(f"✅ Gurux qo'shildi: <b>{info['title']}</b>", parse_mode="HTML")
        await show_groups(cb.message, user_tg_id=cb.from_user.id)
    else:
        await cb.answer("❌ Guruh ma'lumotlarini olib bo'lmadi.", show_alert=True)
    
    await state.clear()
    await cb.answer()

@router.callback_query(F.data.startswith("grp_del_"))
async def delete_group_cb(cb: CallbackQuery):
    group_db_id = int(cb.data.split("_")[2])
    user = db.get_user(cb.from_user.id)
    db.delete_group(group_db_id, user["id"])
    await cb.answer("🗑 Gurux o'chirildi")
    await show_groups_refresh(cb.message, cb.from_user.id)

async def show_groups_refresh(message, user_tg_id):
    user = db.get_user(user_tg_id)
    groups = db.get_groups(user["id"])
    if not groups:
        await message.edit_text("📋 Guruxlar yo'q.")
    else:
        text = f"👥 <b>Guruxlar ({len(groups)} ta):</b>"
        await message.edit_text(text, parse_mode="HTML", reply_markup=inline_groups(groups, user["id"]))

@router.message(F.text.startswith("https://t.me/") | F.text.startswith("-100"))
async def handle_group_link(message: Message, state: FSMContext):
    if not check_sub(message.from_user.id):
        return

    data = await state.get_data()
    if data.get("action") != "add_group":
        return

    link_or_id = message.text.strip()
    user = db.get_user(message.from_user.id)

    try:
        from userbot_manager import get_group_info
        info = await get_group_info(message.from_user.id, link_or_id)
        if info:
            db.add_group(user["id"], info["id"], info["title"], info.get("username", ""))
            await message.answer(
                f"✅ Gurux qo'shildi: <b>{info['title']}</b>",
                parse_mode="HTML",
                reply_markup=main_menu(message.from_user.id, True)
            )
        else:
            await message.answer("❌ Gurux topilmadi. Bot guruxda admin bo'lishiga ishonch hosil qiling.")
    except Exception as e:
        await message.answer(f"❌ Xatolik: {e}")

    await state.clear()

# ── XABAR SOZLASH ─────────────────────────────────────
@router.message(F.text == "✉️ Xabar sozlash")
async def setup_message(message: Message, state: FSMContext):
    if not check_sub(message.from_user.id):
        await message.answer("❌ Obuna kerak!")
        return

    msg = db.get_message(db.get_user(message.from_user.id)["id"])
    current = ""
    if msg:
        current = f"\n\n📝 Hozirgi xabar: <i>{(msg['text'] or '')[:50]}...</i>"

    await message.answer(
        f"✉️ <b>Xabar sozlash</b>{current}\n\n"
        f"Xabar matnini yozing yoki rasm/video yuboring:\n"
        f"(Reklamangizni yozing — telefon raqam, xizmat va h.k.)",
        parse_mode="HTML",
        reply_markup=ReplyKeyboardRemove()
    )
    await state.set_state(MessageStates.waiting_content)

@router.message(MessageStates.waiting_content)
async def process_message_text(message: Message, state: FSMContext):
    text = ""
    media_file_id = ""
    media_type = ""

    if message.text:
        text = message.text
    elif message.photo:
        media_file_id = message.photo[-1].file_id
        media_type = "photo"
        text = message.caption or ""
    elif message.video:
        media_file_id = message.video.file_id
        media_type = "video"
        text = message.caption or ""
    elif message.document:
        media_file_id = message.document.file_id
        media_type = "document"
        text = message.caption or ""
    else:
        await message.answer("❌ Matn yoki media yuboring.")
        return

    await state.update_data(text=text, media_file_id=media_file_id, media_type=media_type)

    markup = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🕒 Vaqt bo'yicha (Interval)", callback_data="set_mode_time")],
        [InlineKeyboardButton(text="💬 Xabar soni bo'yicha", callback_data="set_mode_count")]
    ])

    await message.answer(
        "📥 <b>Yuborish tartibini tanlang:</b>\n\n"
        "1️⃣ <b>Vaqt bo'yicha:</b> Ma'lum daqiqalar o'tganda avtomatik yuboriladi.\n"
        "2️⃣ <b>Xabar soni bo'yicha:</b> Guruhda ma'lum miqdorda yangi xabarlar kelsa yuboriladi.",
        parse_mode="HTML",
        reply_markup=markup
    )
    await state.set_state(MessageStates.waiting_mode)

@router.callback_query(F.data.startswith("set_mode_"), MessageStates.waiting_mode)
async def select_setup_mode(cb: CallbackQuery, state: FSMContext):
    mode = cb.data.split("_")[-1]
    await state.update_data(send_on_activity=(1 if mode == "count" else 0))
    
    if mode == "time":
        await cb.message.edit_text(
            "🕒 <b>Interval belgilang:</b>\n\n"
            "Xabar har qancha daqiqada yuborilsin? (Faqat raqam kiriting)\n\n"
            "Masalan: <code>60</code> (har 1 soatda)",
            parse_mode="HTML"
        )
        await state.set_state(MessageStates.waiting_interval)
    else:
        await cb.message.edit_text(
            "💬 <b>Xabarlar sonini belgilang:</b>\n\n"
            "Har nechta yangi xabardan keyin sizning xabaringiz yuborilsin?\n\n"
            "Masalan: <code>10</code> (har 10 ta xabardan keyin)",
            parse_mode="HTML"
        )
        await state.set_state(MessageStates.waiting_count)
    await cb.answer()

@router.message(MessageStates.waiting_interval)
async def interval_manual(message: Message, state: FSMContext):
    try:
        minutes = int(message.text.strip())
        if minutes < 1:
            await message.answer("❌ Minimum 1 daqiqa.")
            return
        await save_message_final(message, message.from_user.id, state, val=minutes)
    except:
        await message.answer("❌ Faqat raqam kiriting. Masalan: 60")

@router.message(MessageStates.waiting_count)
async def count_manual(message: Message, state: FSMContext):
    try:
        count = int(message.text.strip())
        if count < 1:
            await message.answer("❌ Minimum 1 ta xabar.")
            return
        await save_message_final(message, message.from_user.id, state, val=count)
    except:
        await message.answer("❌ Faqat raqam kiriting. Masalan: 10")

async def save_message_final(message, user_tg_id, state, val):
    data = await state.get_data()
    user = db.get_user(user_tg_id)
    
    send_on_activity = data.get("send_on_activity", 0)
    interval = val if send_on_activity == 0 else 60
    threshold = val if send_on_activity == 1 else 1
    
    db.save_message(
        user["id"],
        text=data.get("text", ""),
        media_file_id=data.get("media_file_id", ""),
        media_type=data.get("media_type", ""),
        interval_minutes=interval,
        send_on_activity=send_on_activity,
        msg_count_threshold=threshold
    )
    
    mode_str = f"🕒 Har {val} daqiqada" if send_on_activity == 0 else f"💬 Har {val} ta xabardan keyin"
    
    await message.answer(
        f"✅ <b>Xabar va tartib saqlandi!</b>\n\n"
        f"🛠 Tanlangan tartib: <b>{mode_str}</b>\n\n"
        f"▶️ Ishni boshlash uchun <b>▶️ Boshlash</b> tugmasini bosing.",
        parse_mode="HTML",
        reply_markup=main_menu(user_tg_id, True)
    )
    await state.clear()

@router.callback_query(F.data == "msg_setup_done")
async def msg_setup_done_cb(cb: CallbackQuery):
    await cb.answer()

# ── BOSHLASH / TO'XTATISH ─────────────────────────────
@router.message(F.text == "▶️ Boshlash")
async def start_sending(message: Message):
    if not check_sub(message.from_user.id):
        await message.answer("❌ Obuna kerak!")
        return

    user = db.get_user(message.from_user.id)
    if not user: return

    session = db.get_session(user["id"])
    if not session:
        await message.answer("❌ <b>Akkaunt ulanmagan!</b>\n\n🏠 Asosiy menyuda '📱 Akkaunt ulash' tugmasini bosing.", parse_mode="HTML")
        return

    groups = db.get_groups(user["id"])
    if not groups:
        await message.answer("❌ <b>Guruhlar yo'q!</b>\n\n👥 Guruxlar bo'limidan guruh qo'shing.", parse_mode="HTML")
        return

    msg = db.get_message(user["id"])
    if not msg:
        await message.answer("❌ <b>Xabar sozlanmagan!</b>\n\n✉️ Xabar sozlash tugmasini bosing.", parse_mode="HTML")
        return

    # Activate in DB
    from database import get_conn
    conn = get_conn()
    conn.execute("UPDATE messages SET is_active=1 WHERE id=?", (msg["id"],))
    conn.commit()
    conn.close()

    hours = msg["interval_minutes"] // 60
    mins = msg["interval_minutes"] % 60
    interval_str = f"{hours} soat {mins} daqiqa" if hours else f"{mins} daqiqa"

    act_status = "YOQILGAN ✅" if msg["send_on_activity"] else "O'CHIRILGAN ❌"
    await message.answer(
        f"🚀 <b>Xizmat ishga tushirildi!</b>\n\n"
        f"📊 <b>Ma'lumotlar:</b>\n"
        f"👥 Guruhlar: {len(groups)} ta\n"
        f"⏰ Interval: har {interval_str}\n"
        f"🔄 Reply Mode: {act_status}\n\n"
        f"Bot endi avtomatik ravishda xabarlaringizni yuborib turadi. ✅",
        parse_mode="HTML"
    )

@router.message(F.text == "⏹ To'xtatish")
async def stop_sending(message: Message):
    user = db.get_user(message.from_user.id)
    if not user: return
    
    # Deactivate in DB
    from database import get_conn
    conn = get_conn()
    conn.execute("UPDATE messages SET is_active=0 WHERE user_id=?", (user["id"],))
    conn.commit()
    conn.close()

    await message.answer(
        "🛑 <b>Xizmat to'xtatildi!</b>\n\n"
        "Qayta ishga tushirish uchun ▶️ Boshlash tugmasini bosing.",
        parse_mode="HTML"
    )

# ── STATISTIKA ────────────────────────────────────────
@router.message(F.text == "📊 Statistika")
async def show_stats(message: Message):
    if not check_sub(message.from_user.id):
        await message.answer("❌ Obuna kerak!")
        return
    
    user = db.get_user(message.from_user.id)
    if not user: return
    
    stats = db.get_stats(user["id"])
    msg = db.get_message(user["id"])
    groups = db.get_groups(user["id"])
    recent_logs = db.get_recent_logs(user["id"], limit=5)

    status_icon = "▶️" if msg and msg["is_active"] else "⏹"
    status_text = "Ishlamoqda" if msg and msg["is_active"] else "To'xtatilgan"
    
    if msg and msg["send_on_activity"]:
        mode = f"💬 Har {msg['msg_count_threshold']} ta xabardan keyin"
    elif msg:
        mode = f"🕒 Har {msg['interval_minutes']} daqiqada"
    else:
        mode = "Noma'lum"
        
    text = f"📊 <b>Statistikangiz:</b>\n\n"
    text += f"━━━━━━━━━━━━━━━\n"
    text += f"⚙️ <b>Holat:</b> {status_icon} {status_text}\n"
    text += f"🛠 <b>Rejim:</b> {mode}\n"
    text += f"👥 <b>Guruhlar:</b> {stats['groups']} ta\n"
    text += f"📬 <b>Jami yuborildi:</b> {stats['total']} ta\n"
    text += f"📅 <b>Bugun yuborildi:</b> {stats['today']} ta\n"
    text += f"━━━━━━━━━━━━━━━\n\n"
    
    if msg:
        preview = msg["text"][:100] + "..." if msg["text"] and len(msg["text"]) > 100 else msg["text"] or "Media xabar"
        text += f"✉️ <b>Faol xabar:</b>\n<i>{preview}</i>\n\n"
        
    if groups:
        group_list = ", ".join([g["group_title"] for g in groups[:5]])
        if len(groups) > 5: group_list += "..."
        text += f"👥 <b>Guruhlar:</b> {group_list}\n\n"
        
    if recent_logs:
        text += f"📝 <b>Oxirgi harakatlar:</b>\n"
        for log in recent_logs:
            time = log["sent_at"][11:16]
            status = "✅" if "ok" in log["status"] else "❌"
            res_mode = "Reply" if "activity" in log["status"] else "Interval"
            text += f"• {time} | {status} <b>{log['group_title'][:15]}</b> ({res_mode})\n"
            text += f"   └ <code>{log['group_id']}</code>\n"
    else:
        text += "📝 <i>Hozircha harakatlar yo'q.</i>"

    await message.answer(text, parse_mode="HTML")

# ── ADMIN PANEL ───────────────────────────────────────
@router.message(Command("users"))
@router.message(F.text == "👥 Barcha foydalanuvchilar")
async def admin_all_users(message: Message):
    if not check_admin(message.from_user.id): return
    
    users = db.get_users_detailed_stats()
    text = f"👥 <b>Foydalanuvchilar ({len(users)} ta):</b>\n\n"
    
    for u in users:
        # Obuna holati
        sub_date = u["subscription_end"][:10] if u["subscription_end"] else "Yo'q"
        is_sub = "✅" if u["subscription_end"] and datetime.fromisoformat(u["subscription_end"]) > datetime.now() else "❌"
        
        # Session va Xabar holati
        session_icon = "📱" if u["has_session"] else "🚫"
        msg_icon = "▶️" if u["has_active_msg"] else "⏹"
        
        # Bugungi statistika
        stats = f"📊 {u['today_sends']}"
        
        name = u["full_name"] or u["username"] or str(u["telegram_id"])
        text += f"{is_sub} <b>{name[:15]}</b>\n"
        text += f"   └ ID: <code>{u['telegram_id']}</code> | {sub_date}\n"
        text += f"   └ {session_icon} Session | {msg_icon} Aktiv | {stats}\n\n"

        if len(text) > 3500: # Telegram message limit
            await message.answer(text, parse_mode="HTML")
            text = ""

    if text:
        await message.answer(text, parse_mode="HTML")

@router.message(F.text == "📊 Umumiy statistika")
async def admin_stats(message: Message):
    if not check_admin(message.from_user.id):
        return
    stats = db.get_admin_stats()
    await message.answer(
        f"📊 <b>Umumiy statistika:</b>\n\n"
        f"👥 Jami foydalanuvchilar: {stats['total_users']}\n"
        f"✅ Faol obunalar: {stats['active_subs']}\n"
        f"📨 Bugun yuborildi: {stats['today_sends']}\n"
        f"📬 Jami yuborildi: {stats['total_sends']}",
        parse_mode="HTML"
    )

@router.message(F.text == "➕ Obuna berish")
async def admin_give_sub(message: Message, state: FSMContext):
    if not check_admin(message.from_user.id):
        return
    await message.answer("👤 Foydalanuvchi Telegram ID sini yuboring:")
    await state.set_state(AdminStates.waiting_user_id)

@router.message(AdminStates.waiting_user_id)
async def admin_get_user_id(message: Message, state: FSMContext):
    try:
        uid = int(message.text.strip())
        user = db.get_user(uid)
        if not user:
            await message.answer("❌ Foydalanuvchi topilmadi.")
            await state.clear()
            return
        await state.update_data(target_user_id=uid)
        await message.answer(
            f"👤 Foydalanuvchi: <b>{user['full_name'] or user['username']}</b>\n\n"
            f"Necha oy obuna berish?",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text="1 oy", callback_data="sub_1"),
                    InlineKeyboardButton(text="3 oy", callback_data="sub_3"),
                    InlineKeyboardButton(text="6 oy", callback_data="sub_6"),
                ]
            ])
        )
        await state.set_state(AdminStates.waiting_months)
    except:
        await message.answer("❌ Noto'g'ri ID.")
        await state.clear()

@router.callback_query(F.data.startswith("sub_"))
async def admin_give_sub_months(cb: CallbackQuery, state: FSMContext):
    if not check_admin(cb.from_user.id):
        return
    months = int(cb.data.split("_")[1])
    data = await state.get_data()
    uid = data.get("target_user_id")
    
    if not uid:
        logger.error(f"ADMIN_SUB_ERROR: target_user_id not found in state for admin {cb.from_user.id}")
        await cb.message.answer("❌ Xatolik: Foydalanuvchi ID si topilmadi. Qaytadan urinib ko'ring.")
        await cb.answer()
        return
        
    logger.info(f"ADMIN_SUB: Admin {cb.from_user.id} giving {months} months to {uid}")
    end_date = db.set_subscription(uid, months)
    await cb.message.answer(
        f"✅ <b>{uid}</b> ga {months} oy obuna berildi.\n"
        f"📅 Muddati: {end_date.strftime('%d.%m.%Y')}",
        parse_mode="HTML"
    )
    try:
        await bot.send_message(
            uid,
            f"🎉 Obunangiz faollashtirildi!\n\n"
            f"📅 Muddati: {end_date.strftime('%d.%m.%Y')} gacha\n\n"
            f"/start buyrug'ini bering."
        )
    except:
        pass
    await state.clear()
    await cb.answer("✅")

@router.message(F.text == "📢 Hammaga xabar")
async def admin_broadcast_start(message: Message, state: FSMContext):
    if not check_admin(message.from_user.id):
        return
    await message.answer("📢 Barcha foydalanuvchilarga yuboriladigan xabarni yozing:")
    await state.set_state(AdminStates.broadcast_text)

@router.message(AdminStates.broadcast_text)
async def admin_broadcast_send(message: Message, state: FSMContext):
    if not check_admin(message.from_user.id):
        return
    users = db.get_all_users()
    sent = 0
    failed = 0
    for u in users:
        try:
            await bot.send_message(u["telegram_id"], message.text)
            sent += 1
            await asyncio.sleep(0.05)
        except:
            failed += 1
    await message.answer(f"✅ Yuborildi: {sent}\n❌ Xatolik: {failed}")
    await state.clear()

@router.message(F.text == "🔙 Asosiy menyu")
async def back_to_main(message: Message):
    if check_admin(message.from_user.id):
        await message.answer("🏠 Admin panel:", reply_markup=admin_menu())

# ── BEKOR QILISH ──────────────────────────────────────
@router.callback_query(F.data == "cancel")
async def cancel_cb(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.answer("Bekor qilindi")
    if check_admin(cb.from_user.id):
        await cb.message.answer("🏠 Admin panel:", reply_markup=admin_menu())
    else:
        subscribed = db.is_subscribed(cb.from_user.id)
        await cb.message.answer("🏠 Asosiy menyu:", reply_markup=main_menu(cb.from_user.id, subscribed))

@router.message(Command("cancel"))
async def cancel_cmd(message: Message, state: FSMContext):
    await state.clear()
    if check_admin(message.from_user.id):
        await message.answer("❌ Bekor qilindi.", reply_markup=admin_menu())
    else:
        subscribed = db.is_subscribed(message.from_user.id)
        await message.answer("❌ Bekor qilindi.", reply_markup=main_menu(message.from_user.id, subscribed))

# ── MAIN ──────────────────────────────────────────────
async def main():
    db.init_db()
    logger.info("🤖 Bot ishga tushdi...")
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())

if __name__ == "__main__":
    asyncio.run(main())
