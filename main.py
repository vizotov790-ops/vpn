
import asyncio
import json
import logging
import os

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


async def handle_http(reader, writer):
    try:
        request_line = await asyncio.wait_for(
            reader.readline(), timeout=5
        )

        if not request_line:
            return

        parts = request_line.decode(
            "utf-8", errors="replace"
        ).strip().split()

        method = parts[0] if parts else "GET"
        path = parts[1] if len(parts) > 1 else "/"

        while True:
            line = await asyncio.wait_for(
                reader.readline(), timeout=5
            )
            if line in (b"\r\n", b"\n", b""):
                break

        if path in ("/", "/health"):
            status = "200 OK"
            body = {
                "name": "NeVPNbot CLOUD",
                "status": "online",
                "telegram_bot": "running",
                "health": "ok",
                "vpn_tunnel": "not_configured"
            }
        else:
            status = "404 Not Found"
            body = {"status": "not_found"}

        content = json.dumps(body).encode("utf-8")

        headers = (
            f"HTTP/1.1 {status}\r\n"
            "Content-Type: application/json; charset=utf-8\r\n"
            f"Content-Length: {len(content)}\r\n"
            "Connection: close\r\n"
            "\r\n"
        ).encode("utf-8")

        writer.write(headers)

        if method != "HEAD":
            writer.write(content)

        await writer.drain()

    except Exception:
        logger.debug("HTTP connection closed")

    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass


async def main():
    if not config.BOT_TOKEN:
        raise RuntimeError(
            "BOT_TOKEN is missing. Set it in Environment Variables."
        )

    await init_db()

    bot = Bot(token=config.BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)

    port = int(os.environ.get("PORT", "10000"))

    server = None

    try:
        await bot.delete_webhook(drop_pending_updates=False)

        server = await asyncio.start_server(
            handle_http,
            host="0.0.0.0",
            port=port,
        )

        logger.info(
            "NeVPNbot CLOUD HTTP server listening on port %s",
            port,
        )

        logger.info(
            "NeVPNbot CLOUD started; Telegram polling enabled."
        )

        async with server:
            await dp.start_polling(
                bot,
                allowed_updates=dp.resolve_used_update_types(),
            )

    finally:
        if server is not None:
            server.close()
            await server.wait_closed()

        await bot.session.close()

        logger.info("NeVPNbot CLOUD stopped")


if __name__ == "__main__":
    asyncio.run(main())
