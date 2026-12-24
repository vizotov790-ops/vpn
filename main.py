
import asyncio
import json
import logging
import os
import sqlite3

from datetime import datetime, timezone

from aiogram import Bot, Dispatcher

from config import config
from bot.handlers import router
from database.db import init_db
from server_core import server_core


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("NeVPN")


HOST = "0.0.0.0"
PORT = int(os.getenv("PORT", "10000"))


def get_active_xray_clients():
    now = int(
        datetime.now(timezone.utc).timestamp()
    )

    connection = sqlite3.connect(
        config.DATABASE,
        timeout=30
    )

    connection.row_factory = sqlite3.Row

    try:
        rows = connection.execute("""
            SELECT DISTINCT
                vc.client_id,
                vc.user_id,
                vc.client_name,
                vc.vless_uuid,
                vc.status
            FROM vpn_clients AS vc
            INNER JOIN subscriptions AS s
                ON s.user_id = vc.user_id
            WHERE vc.status = 'active'
              AND s.status = 'active'
              AND CAST(s.expires_at AS REAL) > ?
            ORDER BY vc.created_at ASC
        """, (now,)).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


async def send_response(
    writer,
    status_code,
    body,
    content_type="application/json"
):
    status_text = {
        200: "OK",
        401: "Unauthorized",
        404: "Not Found",
        503: "Service Unavailable",
        500: "Internal Server Error"
    }.get(status_code, "OK")

    if isinstance(body, dict):
        body = json.dumps(
            body,
            ensure_ascii=False
        )

    payload = body.encode("utf-8")

    headers = (
        f"HTTP/1.1 {status_code} {status_text}\r\n"
        f"Content-Type: {content_type}; charset=utf-8\r\n"
        f"Content-Length: {len(payload)}\r\n"
        "Connection: close\r\n"
        "Cache-Control: no-store\r\n"
        "\r\n"
    )

    writer.write(
        headers.encode("utf-8") + payload
    )

    await writer.drain()


async def handle_http(reader, writer):
    try:
        request = await asyncio.wait_for(
            reader.readuntil(b"\r\n\r\n"),
            timeout=10
        )

        lines = request.decode(
            "utf-8",
            errors="replace"
        ).split("\r\n")

        request_line = lines[0].split()

        if len(request_line) < 2:
            await send_response(
                writer,
                404,
                {"error": "Invalid request"}
            )
            return

        method = request_line[0]
        path = request_line[1]

        headers = {}

        for line in lines[1:]:
            if ":" in line:
                key, value = line.split(":", 1)
                headers[key.strip().lower()] = value.strip()

        if method != "GET":
            await send_response(
                writer,
                404,
                {"error": "Not found"}
            )
            return

        if path in ("/", "/health"):
            await send_response(
                writer,
                200,
                {
                    "name": config.APP_NAME,
                    "version": config.VERSION,
                    "status": "online",
                    "telegram_bot": "running",
                    "health": "ok",
                    "vpn_protocol": "VLESS Reality",
                    "vpn_server": "external"
                }
            )
            return

        if path == "/internal/xray/clients":
            expected_token = config.XRAY_SYNC_TOKEN

            if not expected_token:
                await send_response(
                    writer,
                    503,
                    {"error": "Sync token not configured"}
                )
                return

            authorization = headers.get(
                "authorization",
                ""
            )

            expected_auth = "Bearer " + expected_token

            if authorization != expected_auth:
                await send_response(
                    writer,
                    401,
                    {"error": "Unauthorized"}
                )
                return

            clients = get_active_xray_clients()

            await send_response(
                writer,
                200,
                {
                    "status": "ok",
                    "count": len(clients),
                    "clients": clients
                }
            )
            return

        await send_response(
            writer,
            404,
            {"error": "Not found"}
        )

    except asyncio.TimeoutError:
        logger.warning("HTTP request timeout")

    except Exception:
        logger.exception("HTTP request failed")

        try:
            await send_response(
                writer,
                500,
                {"error": "Internal server error"}
            )
        except Exception:
            pass

    finally:
        writer.close()

        try:
            await writer.wait_closed()
        except Exception:
            pass


async def main():
    if not config.BOT_TOKEN:
        raise RuntimeError(
            "BOT_TOKEN не задан в переменных Render"
        )

    if not config.XRAY_SYNC_TOKEN:
        raise RuntimeError(
            "XRAY_SYNC_TOKEN не задан в Render"
        )

    init_db()
    server_core.initialize()

    bot = Bot(token=config.BOT_TOKEN)
    dp = Dispatcher()

    dp.include_router(router)

    http_server = await asyncio.start_server(
        handle_http,
        HOST,
        PORT
    )

    logger.info(
        "HTTP server started on %s:%s",
        HOST,
        PORT
    )

    try:
        await bot.delete_webhook(
            drop_pending_updates=True
        )

        polling_task = asyncio.create_task(
            dp.start_polling(bot)
        )

        async with http_server:
            await polling_task

    finally:
        http_server.close()
        await http_server.wait_closed()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("NeVPN stopped")
