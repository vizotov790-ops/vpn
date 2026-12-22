import asyncio
import logging
import os
import shutil
import subprocess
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
from xray_config import write_xray_config


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)

logger = logging.getLogger("nevpn.main")

bot = Bot(token=config.BOT_TOKEN)

dp = Dispatcher(storage=MemoryStorage())
dp.include_router(router)

xray_process = None
xray_status = "not_configured"


def find_xray_binary():
    binary = os.getenv(
        "XRAY_BIN",
        os.path.join(os.path.dirname(__file__), "xray")
    )

    if os.path.isfile(binary) and os.access(binary, os.X_OK):
        return binary

    return shutil.which(binary)


async def start_xray():
    global xray_process, xray_status

    binary = find_xray_binary()
    config_path = os.getenv("XRAY_CONFIG_PATH", "xray_config.json")

    if not binary:
        xray_status = "binary_missing"
        logger.warning("Xray binary not found")
        return

    if not os.path.isfile(config_path):
        xray_status = "config_missing"
        logger.warning("Xray config not found: %s", config_path)
        return

    try:
        # Validate the generated config first and print Xray's real error.
        test_process = await asyncio.create_subprocess_exec(
            binary,
            "run",
            "-test",
            "-c",
            config_path,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        test_output, _ = await test_process.communicate()

        if test_process.returncode != 0:
            xray_status = "config_invalid"
            details = test_output.decode("utf-8", errors="replace").strip()
            logger.error(
                "Xray config validation failed (exit %s):\n%s",
                test_process.returncode,
                details[-6000:] if details else "No diagnostic output"
            )
            return

        logger.info("Xray config validation successful")

        # Keep Xray diagnostics visible in Render Logs.
        xray_process = await asyncio.create_subprocess_exec(
            binary,
            "run",
            "-c",
            config_path,
            stdout=subprocess.DEVNULL,
            stderr=None,
        )

        await asyncio.sleep(1.0)

        if xray_process.returncode is not None:
            xray_status = "startup_failed"
            logger.error(
                "Xray exited during startup: %s",
                xray_process.returncode
            )
            xray_process = None
            return

        xray_status = "running"
        logger.info("Xray process started successfully")

    except Exception:
        xray_status = "startup_failed"
        logger.exception("Could not start Xray")


async def stop_xray():
    global xray_process, xray_status

    if xray_process and xray_process.returncode is None:
        xray_process.terminate()

        try:
            await asyncio.wait_for(xray_process.wait(), timeout=10)
        except asyncio.TimeoutError:
            xray_process.kill()
            await xray_process.wait()

    xray_process = None
    xray_status = "stopped"


@asynccontextmanager
async def lifespan(app: FastAPI):
    global xray_status

    config.validate()

    await init_db()
    await server_core.initialize()

    # Build the Xray client list from the SQLite VPN device database.
    try:
        config_path, client_count = await write_xray_config(server_core)
        logger.info(
            "Xray config generated: %s; registered devices: %s",
            config_path,
            client_count,
        )
        await start_xray()
    except Exception:
        xray_status = "config_generation_failed"
        logger.exception("Could not generate Xray configuration")

    await bot.set_webhook(
        url=f"{config.WEBHOOK_URL}/telegram",
        secret_token=config.WEBHOOK_SECRET,
        allowed_updates=dp.resolve_used_update_types(),
    )

    logger.info("NEVPNBOT ULTRA MAX STARTED")
    logger.info("NEVPN SERVER CORE INITIALIZED")
    logger.info("TELEGRAM WEBHOOK CONFIGURED")
    logger.info("XRAY STATUS: %s", xray_status)

    try:
        yield
    finally:
        await stop_xray()
        await bot.session.close()
        logger.info("NEVPNBOT PROCESS STOPPED")


app = FastAPI(
    title="NeVPNbot ULTRA MAX",
    version="2.4 XRAY DIAGNOSTICS",
    lifespan=lifespan,
)

attach_gateway(app)


@app.api_route("/", methods=["GET", "HEAD"])
async def home():
    return {
        "name": "NeVPNbot ULTRA MAX",
        "version": "2.4",
        "status": "online",
        "gateway": "enabled",
        "server_core": "initialized",
        "client_manager": "loaded",
        "subscription_system": "enabled",
        "xray": xray_status,
        "vpn_tunnel": (
            "process_running" if xray_status == "running" else "unavailable"
        ),
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "service": "NEVPNBOT",
        "server_core": "initialized",
        "xray": xray_status,
    }


@app.post("/telegram")
async def telegram_webhook(request: Request):
    secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token")

    if secret != config.WEBHOOK_SECRET:
        raise HTTPException(status_code=403, detail="Forbidden")

    try:
        data = await request.json()
        update = Update.model_validate(data, context={"bot": bot})
        await dp.feed_update(bot, update)
        return {"ok": True}

    except Exception:
        logger.exception("Telegram update processing failed")
        raise HTTPException(
            status_code=500,
            detail="Update processing failed",
        )
