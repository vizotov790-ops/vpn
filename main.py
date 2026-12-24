
import asyncio
import json
import logging
import os
import sqlite3
import time
from pathlib import Path

from aiogram import Bot, Dispatcher

from config import config
from bot.handlers import router
from database.db import init_db
from server_core import server_core


# ==========================================
# NEVPNBOT CLOUD — ASTRA REALITY
# ==========================================

HOST = "0.0.0.0"
PORT = int(os.getenv("PORT", "10000"))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s"
)

logger = logging.getLogger("NeVPNbot")


# ==========================================
# DATABASE
# ==========================================

def get_active_xray_clients():
    """Получение активных VPN-клиентов."""

    database_path = config.DATABASE

    if not os.path.exists(database_path):
        logger.error("Database not found: %s", database_path)
        return []

    now = time.time()

    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row

    try:
        cursor = connection.cursor()

        cursor.execute("""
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
        """, (now,))

        rows = cursor.fetchall()

        return [
            {
                "client_id": row["client_id"],
                "user_id": row["user_id"],
                "client_name": row["client_name"],
                "vless_uuid": row["vless_uuid"],
                "status": row["status"]
            }
            for row in rows
        ]

    finally:
        connection.close()


# ==========================================
# HTTP RESPONSE
# ==========================================

async def send_response(writer, status, data):
    """Отправка HTTP JSON-ответа."""

    body = json.dumps(
        data,
        ensure_ascii=False
    ).encode("utf-8")

    reasons = {
        200: "OK",
        401: "Unauthorized",
        404: "Not Found",
        500: "Internal Server Error",
        503: "Service Unavailable"
    }

    reason = reasons.get(status, "Unknown")

    headers = (
        f"HTTP/1.1 {status} {reason}\r\n"
        "Content-Type: application/json; charset=utf-8\r\n"
        f"Content-Length: {len(body)}\r\n"
        "Connection: close\r\n"
        "\r\n"
    )

    writer.write(headers.encode("utf-8") + body)
    await writer.drain()


# ==========================================
# HTTP HANDLER
# ==========================================

async def handle_http(reader, writer):

    try:
        raw_request = await asyncio.wait_for(
            reader.readuntil(b"\r\n\r\n"),
            timeout=10
        )

        request = raw_request.decode(
            "utf-8",
            errors="ignore"
        )

        lines = request.split("\r\n")

        if not lines:
            return

        request_parts = lines[0].split()

        if len(request_parts) < 2:
            return

        method = request_parts[0].upper()
        path = request_parts[1]

        headers = {}

        for line in lines[1:]:
            if ":" in line:
                key, value = line.split(":", 1)
                headers[key.strip().lower()] = value.strip()

        # ----------------------------------
        # HEALTH CHECK
        # ----------------------------------

        if method == "GET" and path in ("/", "/health"):

            await send_response(
                writer,
                200,
                {
                    "app": config.APP_NAME,
                    "version": config.VERSION,
                    "status": "online",
                    "telegram_bot": "running",
                    "health": "ok",
                    "vpn_protocol": "VLESS Reality"
                }
            )

            return

        # ----------------------------------
        # XRAY CLIENT SYNCHRONIZATION
        # ----------------------------------

        if method == "GET" and path == "/internal/xray/clients":

            expected_token = config.XRAY_SYNC_TOKEN

            if not expected_token:
                await send_response(
                    writer,
                    503,
                    {
                        "status": "error",
                        "message": "XRAY_SYNC_TOKEN is not configured"
                    }
                )
                return

            authorization = headers.get("authorization", "")

            expected_authorization = f"Bearer {expected_token}"

            if authorization != expected_authorization:
                await send_response(
                    writer,
                    401,
                    {
                        "status": "error",
                        "message": "Unauthorized"
                    }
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

        # ----------------------------------
        # UNKNOWN ROUTE
        # ----------------------------------

        await send_response(
            writer,
            404,
            {
                "status": "error",
                "message": "Not found"
            }
        )

    except asyncio.IncompleteReadError:
        # Render health-check может закрыть соединение.
        logger.debug("HTTP connection closed before request completed")

    except asyncio.TimeoutError:
        logger.debug("HTTP request timeout")

    except Exception:
        logger.exception("HTTP handler error")

        try:
            await send_response(
                writer,
                500,
                {
                    "status": "error",
                    "message": "Internal server error"
                }
            )
        except Exception:
            pass

    finally:
        try:
            writer.close()
            await writer.wait_closed()
        except Exception:
            pass


# ==========================================
# MAIN
# ==========================================

async def main():

    logger.info("Starting %s", config.APP_NAME)

    if not config.BOT_TOKEN:
        raise RuntimeError(
            "BOT_TOKEN is missing in Render Environment"
        )

    # Создаём папку базы, если её ещё нет.
    database_path = Path(config.DATABASE)

    if database_path.parent != Path("."):
        database_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

    # ВАЖНО: база инициализируется ДО запуска бота.
    # init_db — асинхронная функция.
    logger.info("Initializing database...")

    await init_db()

    logger.info("Database initialization completed")

    # Инициализация VPN-ядра.
    server_core.initialize()

    logger.info("VPN server core initialized")

    # --------------------------------------
    # TELEGRAM BOT
    # --------------------------------------

    bot = Bot(token=config.BOT_TOKEN)

    dispatcher = Dispatcher()
    dispatcher.include_router(router)

    # --------------------------------------
    # HTTP SERVER FOR RENDER
    # --------------------------------------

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
        # Удаляем webhook перед Long Polling.
        await bot.delete_webhook()

        logger.info("Starting Telegram polling...")

        await dispatcher.start_polling(
            bot,
            allowed_updates=dispatcher.resolve_used_update_types()
        )

    finally:
        logger.info("Stopping NeVPNbot...")

        http_server.close()
        await http_server.wait_closed()

        await bot.session.close()

        logger.info("NeVPNbot stopped")


# ==========================================
# ENTRY POINT
# ==========================================

if __name__ == "__main__":

    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        logger.info("Application stopped manually")

    except Exception:
        logger.exception("CRITICAL APPLICATION ERROR")
        raise
