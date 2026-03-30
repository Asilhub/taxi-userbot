import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

import database as db
from config import BOT_TOKEN
from scheduler import run_scheduler, run_session_monitor

import sdnotify
n = sdnotify.SystemdNotifier()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler("taxibot.log")
    ]
)
logger = logging.getLogger(__name__)

async def watchdog_task():
    """Systemd ga 'READY=1' va har 20 soniyada 'WATCHDOG=1' signalini yuboradi"""
    n.notify("READY=1")
    logger.info("📡 Systemd READY signal yuborildi.")
    while True:
        await asyncio.sleep(20)
        n.notify("WATCHDOG=1")


import signal

async def main():
    logger.info("🚀 TaxiBot ishga tushmoqda...")

    # DB ni ishga tushir
    db.init_db()

    # Bot va Dispatcher
    from bot import bot, dp
    from userbot_manager import disconnect_all

    # Shutdown event
    stop_event = asyncio.Event()

    def signal_handler():
        logger.info("🛑 Signal qabul qilindi, bot to'xtatilmoqda...")
        stop_event.set()

    # Signal handlerlarni ro'yxatdan o'tkazish
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, signal_handler)

    # Bot va Scheduler parallel ishlatish
    bot_task = asyncio.create_task(
        dp.start_polling(bot, handle_signals=False, allowed_updates=dp.resolve_used_update_types())
    )
    scheduler_task = asyncio.create_task(run_scheduler())
    session_monitor_task = asyncio.create_task(run_session_monitor())
    watchdog_t = asyncio.create_task(watchdog_task())

    logger.info("✅ Bot, Scheduler va Session Monitor ishga tushdi!")

    # Kutish (stop_event set bo'lguncha)
    await stop_event.wait()
    logger.info("🔄 Bot to'xtashni boshladi...")
    
    # Tasklarni to'xtatish
    bot_task.cancel()
    scheduler_task.cancel()
    session_monitor_task.cancel()
    watchdog_t.cancel()
    
    # Tasklarni yakunlanishini kutamiz (maksimum 5 soniya)
    try:
        await asyncio.wait_for(
            asyncio.gather(bot_task, scheduler_task, session_monitor_task, watchdog_t, return_exceptions=True),
            timeout=5.0
        )
    except asyncio.TimeoutError:
        logger.warning("⚠️ Ayrim tasklar vaqtida to'xtamadi, majburiy davom etamiz.")
    except Exception as e:
        logger.error(f"Tasks cancel error: {e}")
    
    # ── GRACEFUL CLEANUP ────────────────────────────
    try:
        logger.info("🔌 Userbot sessiyalari yopilmoqda...")
        await asyncio.wait_for(disconnect_all(), timeout=10.0) # Telethon
    except asyncio.TimeoutError:
        logger.error("❌ Userbot sessiyalari yopishda timeout bo'ldi!")
    except Exception as e:
        logger.error(f"Disconnect error: {e}")
    
    try:
        logger.info("🤖 Bot sessiyasi yopilmoqda...")
        await asyncio.wait_for(bot.session.close(), timeout=5.0) # Aiogram
    except:
        pass
    
    logger.info("💾 Ma'lumotlar bazasi xavfsiz holatda.")
    logger.info("👋 Xayr! TaxiBot muvaffaqiyatli to'xtadi.")


if __name__ == "__main__":
    try:
        # Standard loop initialization
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(main())
    except (KeyboardInterrupt, SystemExit, asyncio.CancelledError):
        pass
    except Exception as e:
        logger.critical(f"Bot kutilmaganda to'xtadi: {e}")
    finally:
        loop.close()
        logger.info("🏁 Loop yopildi.")
