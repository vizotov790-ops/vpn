import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from config import config
from bot.handlers import router
from database.db import init_db

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("nevpn.cloud")


async def main():
    if not config.BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is missing. Set it in the host's environment variables.")

    await init_db()

    bot = Bot(token=config.BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)

    # Polling and webhook cannot be active simultaneously for the same bot.
    # Delete any old webhook before starting this polling worker.
    await bot.delete_webhook(drop_pending_updates=False)

    logger.info("NeVPNbot CLOUD started; VPN tunnel is not hosted by this bot worker.")
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()
        logger.info("NeVPNbot CLOUD stopped")


if __name__ == "__main__":
    asyncio.run(main())
