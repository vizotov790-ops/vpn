
import asyncio
import hmac
import logging
import os

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

logger = logging.getLogger("nevpn.gateway")

GATEWAY_SECRET = os.getenv("GATEWAY_SECRET", "")
MAX_CONNECTIONS = int(os.getenv("GATEWAY_MAX_CONNECTIONS", "50"))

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
            "vpn_tunnel": "not_configured"
        }

    @app.websocket("/tunnel")
    async def tunnel(websocket: WebSocket):

        if not GATEWAY_SECRET:
            await websocket.close(
                code=1011,
                reason="Gateway secret is not configured"
            )
            return

        await websocket.accept()

        if _connection_limit.locked():
            await websocket.close(
                code=1013,
                reason="Gateway is busy"
            )
            return

        await _connection_limit.acquire()
        connection_id = id(websocket)
        _connections.add(connection_id)

        try:
            try:
                auth = await asyncio.wait_for(
                    websocket.receive_json(),
                    timeout=10
                )
            except asyncio.TimeoutError:
                await websocket.close(
                    code=1008,
                    reason="Authentication timeout"
                )
                return

            supplied_secret = str(auth.get("secret", ""))

            if not hmac.compare_digest(
                supplied_secret,
                GATEWAY_SECRET
            ):
                await websocket.close(
                    code=1008,
                    reason="Authentication failed"
                )
                return

            await websocket.send_json({
                "type": "connected",
                "service": "NEVPN GATEWAY CORE",
                "transport": "websocket",
                "tunnel": "not_configured"
            })

            while True:
                message = await websocket.receive_json()
                message_type = message.get("type")

                if message_type == "ping":
                    await websocket.send_json({
                        "type": "pong"
                    })

                elif message_type == "disconnect":
                    await websocket.send_json({
                        "type": "disconnected"
                    })
                    break

                else:
                    await websocket.send_json({
                        "type": "error",
                        "message": "Unsupported message type"
                    })

        except WebSocketDisconnect:
            logger.info("Gateway client disconnected")

        except Exception:
            logger.exception("Gateway connection error")
            try:
                await websocket.close(
                    code=1011,
                    reason="Internal gateway error"
                )
            except Exception:
                pass

        finally:
            _connections.discard(connection_id)
            _connection_limit.release()
