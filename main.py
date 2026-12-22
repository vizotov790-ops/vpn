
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
from server_core import server_core


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)

logger = logging.getLogger("nevpn.main")

bot = Bot(token=config.BOT_TOKEN)

dp = Dispatcher(storage=MemoryStorage())
dp.include_router(router)


@asynccontextmanager
async def lifespan(app: FastAPI):
    config.validate()

    # Инициализация основной базы
    await init_db()

    # Инициализация NEVPN SERVER CORE
    await server_core.initialize()

    # Настройка Telegram webhook
    await bot.set_webhook(
        url=f"{config.WEBHOOK_URL}/telegram",
        secret_token=config.WEBHOOK_SECRET,
        allowed_updates=dp.resolve_used_update_types()
    )

    logger.info("NEVPNBOT ULTRA MAX STARTED")
    logger.info("NEVPN SERVER CORE INITIALIZED")
    logger.info("VPN CLIENT DATABASE READY")
    logger.info("TELEGRAM WEBHOOK CONFIGURED")

    try:
        yield
    finally:
        await bot.session.close()
        logger.info("NEVPNBOT PROCESS STOPPED")


app = FastAPI(
    title="NeVPNbot ULTRA MAX",
    version="2.1 SERVER CORE",
    lifespan=lifespan
)

attach_gateway(app)


@app.api_route("/", methods=["GET", "HEAD"])
async def home():
    return {
        "name": "NeVPNbot ULTRA MAX",
        "version": "2.1",
        "status": "online",
        "gateway": "enabled",
        "server_core": "initialized",
        "client_manager": "loaded",
        "subscription_system": "enabled",
        "vpn_tunnel": "not_configured"
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "service": "NEVPNBOT",
        "server_core": "initialized"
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
