import asyncio
import json
import logging
import os
import sqlite3
from datetime import datetime, timezone

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from config import config
from bot.handlers import router
from database.db import init_db
from server_core import server_core


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

logger = logging.getLogger("nevpn.cloud")

HOST = "0.0.0.0"
PORT = int(os.getenv("PORT", "10000"))
XRAY_SYNC_TOKEN = os.getenv("XRAY_SYNC_TOKEN", "").strip()


def get_active_xray_clients():
    """Возвращает только клиентов с действующей подпиской."""

    connection = sqlite3.connect(config.DATABASE)
    connection.row_factory = sqlite3.Row

    try:
        now = datetime.now(timezone.utc).isoformat()

        rows = connection.execute(
            """
            SELECT
                vc.client_id,
                vc.user_id,
                vc.client_name,
                vc.vless_uuid
            FROM vpn_clients AS vc
            INNER JOIN subscriptions AS s
                ON s.user_id = vc.user_id
            WHERE
                vc.status = 'active'
                AND s.status = 'active'
                AND s.expires_at > ?
            ORDER BY vc.created_at ASC
            """,
            (now,),
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


async def handle_http(reader, writer):
    try:
        request = await asyncio.wait_for(
            reader.read(16384),
            timeout=10,
        )

        if not request:
            return

        header = request.decode(
            "utf-8",
            errors="ignore",
        ).split("\r\n")

        request_line = header[0].split()

        if len(request_line) < 2:
            return

        method, path = request_line[0], request_line[1]

        headers = {}

        for line in header[1:]:
            if not line:
                break

            if ":" in line:
                key, value = line.split(":", 1)
                headers[key.strip().lower()] = value.strip()

        status = "200 OK"
        content_type = "application/json; charset=utf-8"

        if method != "GET":
            status = "405 Method Not Allowed"
            response = {"error": "method_not_allowed"}

        elif path in ("/", "/health"):
            response = {
                "name": config.APP_NAME,
                "version": config.VERSION,
                "status": "online",
                "telegram_bot": "running",
                "health": "ok",
                "vpn_protocol": "VLESS Reality",
            }

        elif path == "/internal/xray/clients":
            authorization = headers.get("authorization", "")

            if not XRAY_SYNC_TOKEN:
                status = "503 Service Unavailable"
                response = {"error": "xray_sync_token_not_configured"}

            elif authorization != f"Bearer {XRAY_SYNC_TOKEN}":
                status = "401 Unauthorized"
                response = {"error": "unauthorized"}

            else:
                clients = get_active_xray_clients()

                response = {
                    "status": "ok",
                    "count": len(clients),
                    "clients": clients,
                }

        else:
            status = "404 Not Found"
            response = {"error": "not_found"}

        body = json.dumps(
            response,
            ensure_ascii=False,
        ).encode("utf-8")

        response_headers = (
            f"HTTP/1.1 {status}\r\n"
            f"Content-Type: {content_type}\r\n"
            f"Content-Length: {len(body)}\r\n"
            "Connection: close\r\n"
            "Cache-Control: no-store\r\n"
            "\r\n"
        ).encode("utf-8")

        writer.write(response_headers + body)
        await writer.drain()

    except Exception:
        logger.exception("HTTP request error")

    finally:
        writer.close()

        try:
            await writer.wait_closed()
        except Exception:
            pass


async def main():
    if not config.BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is not configured")

    init_db()
    server_core.initialize()

    bot = Bot(token=config.BOT_TOKEN)

    dp = Dispatcher(
        storage=MemoryStorage()
    )

    dp.include_router(router)

    http_server = await asyncio.start_server(
        handle_http,
        HOST,
        PORT,
    )

    logger.info("HTTP server started on port %s", PORT)

    try:
        await bot.delete_webhook(
            drop_pending_updates=True
        )

        await dp.start_polling(bot)

    finally:
        http_server.close()
        await http_server.wait_closed()

        await bot.session.close()

        logger.info("NeVPNbot stopped")


if __name__ == "__main__":
    asyncio.run(main())
