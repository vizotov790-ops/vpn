import asyncio
import hmac
import logging
import os

import websockets
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

logger = logging.getLogger("nevpn.gateway")

GATEWAY_SECRET = os.getenv("GATEWAY_SECRET", "")
MAX_CONNECTIONS = max(1, int(os.getenv("GATEWAY_MAX_CONNECTIONS", "50")))

# Xray must listen locally with VLESS + WebSocket transport on this address/path.
XRAY_WS_URL = os.getenv("XRAY_WS_URL", "ws://127.0.0.1:10000/vless")

_connections = set()
_connection_limit = asyncio.Semaphore(MAX_CONNECTIONS)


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
        }

    @app.websocket("/tunnel")
    async def tunnel(websocket: WebSocket):
        # This is the existing authenticated control tunnel. It is not the VPN data path.
        if not GATEWAY_SECRET:
            await websocket.close(
                code=1011,
                reason="Gateway secret is not configured",
            )
            return

        await websocket.accept()

        try:
            await asyncio.wait_for(_connection_limit.acquire(), timeout=1)
        except asyncio.TimeoutError:
            await websocket.close(code=1013, reason="Gateway is busy")
            return

        connection_id = id(websocket)
        _connections.add(connection_id)

        try:
            try:
                auth = await asyncio.wait_for(websocket.receive_json(), timeout=10)
            except asyncio.TimeoutError:
                await websocket.close(code=1008, reason="Authentication timeout")
                return

            supplied_secret = str(auth.get("secret", ""))
            if not hmac.compare_digest(supplied_secret, GATEWAY_SECRET):
                await websocket.close(code=1008, reason="Authentication failed")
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
                    await websocket.send_json({"type": "disconnected"})
                    break
                else:
                    await websocket.send_json({
                        "type": "error",
                        "message": "Unsupported message type",
                    })

        except WebSocketDisconnect:
            logger.info("Gateway control client disconnected")
        except Exception:
            logger.exception("Gateway control connection error")
            try:
                await websocket.close(code=1011, reason="Internal gateway error")
            except Exception:
                pass
        finally:
            _connections.discard(connection_id)
            _connection_limit.release()

    @app.websocket("/vless")
    async def vless_proxy(websocket: WebSocket):
        # VLESS authentication is performed by Xray using the UUID in the VLESS
        # protocol header. This endpoint only forwards binary WebSocket frames.
        await websocket.accept()

        try:
            await asyncio.wait_for(_connection_limit.acquire(), timeout=1)
        except asyncio.TimeoutError:
            await websocket.close(code=1013, reason="Gateway is busy")
            return

        connection_id = id(websocket)
        _connections.add(connection_id)

        try:
            async with websockets.connect(
                XRAY_WS_URL,
                open_timeout=10,
                close_timeout=5,
                ping_interval=20,
                ping_timeout=20,
                max_size=None,
            ) as upstream:

                async def client_to_xray():
                    while True:
                        message = await websocket.receive()
                        if message["type"] == "websocket.disconnect":
                            break

                        data = message.get("bytes")
                        if data is not None:
                            await upstream.send(data)
                        elif message.get("text") is not None:
                            # VLESS over WebSocket is binary; reject text frames.
                            raise ValueError("Text frames are not supported")

                async def xray_to_client():
                    async for message in upstream:
                        if isinstance(message, bytes):
                            await websocket.send_bytes(message)
                        else:
                            await websocket.send_text(message)

                tasks = {
                    asyncio.create_task(client_to_xray()),
                    asyncio.create_task(xray_to_client()),
                }
                done, pending = await asyncio.wait(
                    tasks,
                    return_when=asyncio.FIRST_COMPLETED,
                )

                for task in pending:
                    task.cancel()
                await asyncio.gather(*pending, return_exceptions=True)

                for task in done:
                    error = task.exception()
                    if error and not isinstance(error, WebSocketDisconnect):
                        raise error

        except WebSocketDisconnect:
            logger.info("VLESS client disconnected")
        except Exception:
            logger.exception("VLESS WebSocket proxy error")
            try:
                await websocket.close(code=1011, reason="VPN upstream unavailable")
            except Exception:
                pass
        finally:
            _connections.discard(connection_id)
            _connection_limit.release()
