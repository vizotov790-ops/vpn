
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, HTTPException
from aiogram import Bot, Dispatcher
from aiogram.types import Update
from aiogram.fsm.storage.memory import MemoryStorage

from config import config
from bot.handlers import router
from database.db import init_db
from gateway import attach_gateway


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)

logger = logging.getLogger("nevpn.main")

bot = Bot(token=config.BOT_TOKEN)

# FSM для сценариев админ-панели
dp = Dispatcher(storage=MemoryStorage())
dp.include_router(router)


@asynccontextmanager
async def lifespan(app: FastAPI):
    config.validate()

    await init_db()

    await bot.set_webhook(
        url=f"{config.WEBHOOK_URL}/telegram",
        secret_token=config.WEBHOOK_SECRET,
        allowed_updates=dp.resolve_used_update_types()
    )

    logger.info("NEVPNBOT ULTRA MAX STARTED")
    logger.info("SUBSCRIPTION SYSTEM LOADED")
    logger.info("ADMIN FSM STORAGE ENABLED")
    logger.info("TELEGRAM WEBHOOK CONFIGURED")

    try:
        yield
    finally:
        await bot.session.close()
        logger.info("NEVPNBOT PROCESS STOPPED")


app = FastAPI(
    title="NeVPNbot ULTRA MAX",
    version="2.0",
    lifespan=lifespan
)

attach_gateway(app)


@app.api_route("/", methods=["GET", "HEAD"])
async def home():
    return {
        "name": "NeVPNbot ULTRA MAX",
        "version": "2.0",
        "status": "online",
        "gateway": "enabled",
        "subscription_system": "enabled",
        "vpn_tunnel": "not_configured"
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "service": "NEVPNBOT",
        "subscriptions": "enabled"
    }


@app.post("/telegram")
async def telegram_webhook(request: Request):
    secret = request.headers.get(
        "X-Telegram-Bot-Api-Secret-Token"
    )

    if secret != config.WEBHOOK_SECRET:
        raise HTTPException(
            status_code=403,
            detail="Forbidden"
        )

    try:
        data = await request.json()

        update = Update.model_validate(
            data,
            context={"bot": bot}
        )

        await dp.feed_update(bot, update)

        return {"ok": True}

    except Exception:
        logger.exception(
            "Telegram update processing failed"
        )

        raise HTTPException(
            status_code=500,
            detail="Update processing failed"
        )
