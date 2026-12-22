
import asyncio
import hmac
import logging
import os

import websockets
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

logger = logging.getLogger("nevpn.gateway")

GATEWAY_SECRET = os.getenv("GATEWAY_SECRET", "")
MAX_CONNECTIONS = int(os.getenv("GATEWAY_MAX_CONNECTIONS", "50"))
VLESS_LOCAL_PORT = int(os.getenv("VLESS_LOCAL_PORT", "10000"))
VLESS_LOCAL_URL = f"ws://127.0.0.1:{VLESS_LOCAL_PORT}/vless"

_connections = set()
_connection_limit = asyncio.Semaphore(MAX_CONNECTIONS)


async def acquire_connection(websocket: WebSocket):
    try:
        await asyncio.wait_for(_connection_limit.acquire(), timeout=1)
        connection_id = id(websocket)
        _connections.add(connection_id)
        return connection_id
    except asyncio.TimeoutError:
        await websocket.close(code=1013, reason="Gateway is busy")
        return None


def release_connection(connection_id):
    if connection_id is not None:
        _connections.discard(connection_id)
        _connection_limit.release()


def attach_gateway(app: FastAPI):

    @app.get("/gateway/health")
    async def gateway_health():
        return {
            "service": "NEVPN GATEWAY CORE",
            "status": "online",
            "active_connections": len(_connections),
            "max_connections": MAX_CONNECTIONS,
            "transport": "websocket",
            "vpn_tunnel": "proxy_configured_not_verified",
            "vless_local_port": VLESS_LOCAL_PORT,
        }

    # Existing control connection. Kept for compatibility.
    @app.websocket("/tunnel")
    async def tunnel(websocket: WebSocket):
        if not GATEWAY_SECRET:
            await websocket.close(
                code=1011,
                reason="Gateway secret is not configured"
            )
            return

        await websocket.accept()
        connection_id = await acquire_connection(websocket)
        if connection_id is None:
            return

        try:
            try:
                auth = await asyncio.wait_for(
                    websocket.receive_json(), timeout=10
                )
            except asyncio.TimeoutError:
                await websocket.close(
                    code=1008, reason="Authentication timeout"
                )
                return

            supplied_secret = str(auth.get("secret", ""))

            if not hmac.compare_digest(
                supplied_secret, GATEWAY_SECRET
            ):
                await websocket.close(
                    code=1008, reason="Authentication failed"
                )
                return

            await websocket.send_json({
                "type": "connected",
                "service": "NEVPN GATEWAY CORE",
                "transport": "websocket",
                "tunnel": "control_only",
            })

            while True:
                message = await websocket.receive_json()
                message_type = message.get("type")

                if message_type == "ping":
                    await websocket.send_json({"type": "pong"})
                elif message_type == "disconnect":
                    await websocket.send_json({
                        "type": "disconnected"
                    })
                    break
                else:
                    await websocket.send_json({
                        "type": "error",
                        "message": "Unsupported message type",
                    })

        except WebSocketDisconnect:
            logger.info("Gateway control client disconnected")
        except Exception:
            logger.exception("Gateway control error")
        finally:
            release_connection(connection_id)

    # VLESS over WebSocket bridge to local Xray.
    @app.websocket("/vless")
    async def vless_proxy(websocket: WebSocket):
        await websocket.accept()

        connection_id = await acquire_connection(websocket)
        if connection_id is None:
            return

        try:
            async with websockets.connect(
                VLESS_LOCAL_URL,
                max_size=None,
                ping_interval=None,
                open_timeout=10,
                close_timeout=5,
            ) as upstream:

                async def client_to_xray():
                    while True:
                        frame = await websocket.receive()

                        if frame["type"] == "websocket.disconnect":
                            break

                        data = frame.get("bytes")
                        if data is not None:
                            await upstream.send(data)
                        elif frame.get("text") is not None:
                            raise ValueError(
                                "VLESS requires binary WebSocket frames"
                            )

                async def xray_to_client():
                    async for data in upstream:
                        if isinstance(data, bytes):
                            await websocket.send_bytes(data)
                        else:
                            await websocket.send_text(data)

                tasks = [
                    asyncio.create_task(client_to_xray()),
                    asyncio.create_task(xray_to_client()),
                ]

                done, pending = await asyncio.wait(
                    tasks,
                    return_when=asyncio.FIRST_COMPLETED,
                )

                for task in pending:
                    task.cancel()

                await asyncio.gather(
                    *pending, return_exceptions=True
                )

                for task in done:
                    exception = task.exception()
                    if exception:
                        raise exception

        except WebSocketDisconnect:
            logger.info("VLESS client disconnected")
        except Exception:
            logger.exception("VLESS proxy connection failed")
            try:
                await websocket.close(
                    code=1011,
                    reason="VLESS upstream unavailable",
                )
            except Exception:
                pass
        finally:
            release_connection(connection_id)
