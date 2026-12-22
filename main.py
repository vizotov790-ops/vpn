import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, HTTPException
from aiogram import Bot, Dispatcher
from aiogram.types import Update

from config import config
from bot.handlers import router
from database.db import init_db


logging.basicConfig(level=logging.INFO)

bot = Bot(token=config.BOT_TOKEN)
dp = Dispatcher()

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

    logging.info("NEVPNBOT ULTRA MAX STARTED")

    yield

    await bot.delete_webhook()
    await bot.session.close()


app = FastAPI(
    title="NeVPNbot ULTRA MAX",
    version="1.0",
    lifespan=lifespan
)


@app.get("/")
async def home():

    return {
        "name": "NeVPNbot ULTRA MAX",
        "version": "1.0",
        "status": "online"
    }


@app.get("/health")
async def health():

    return {
        "status": "healthy"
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

    data = await request.json()

    update = Update.model_validate(
        data,
        context={"bot": bot}
    )

    await dp.feed_update(bot, update)

    return {"ok": True}
