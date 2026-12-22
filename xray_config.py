import json
import os
import uuid
from pathlib import Path


def build_xray_config(clients):
    """Build a VLESS-over-WebSocket inbound from registered device UUIDs."""
    xray_clients = []

    for client in clients:
        if client.get("status") not in ("pending", "active"):
            continue

        client_uuid = str(client.get("vless_uuid") or "").strip()
        if not client_uuid:
            continue

        try:
            client_uuid = str(uuid.UUID(client_uuid))
        except (ValueError, TypeError, AttributeError):
            continue

        user_id = str(client.get("user_id", "user"))
        device_name = str(client.get("client_name", "device"))
        email = f"u{user_id}-{device_name}"[:128]

        xray_clients.append({
            "id": client_uuid,
            "email": email
        })

    # Render uses its own public HTTP port (commonly 10000).
    # Keep Xray on a separate loopback-only port to avoid EADDRINUSE.
    xray_port = int(os.getenv("XRAY_LOCAL_PORT", "10001"))

    return {
        "log": {
            "loglevel": "warning"
        },
        "inbounds": [
            {
                "tag": "vless-ws-local",
                "listen": "127.0.0.1",
                "port": xray_port,
                "protocol": "vless",
                "settings": {
                    "clients": xray_clients,
                    "decryption": "none"
                },
                "streamSettings": {
                    "network": "ws",
                    "security": "none",
                    "wsSettings": {
                        "path": "/vless"
                    }
                },
                "sniffing": {
                    "enabled": False
                }
            }
        ],
        "outbounds": [
            {
                "tag": "direct",
                "protocol": "freedom",
                "settings": {}
            },
            {
                "tag": "blocked",
                "protocol": "blackhole",
                "settings": {}
            }
        ],
        "routing": {
            "domainStrategy": "AsIs",
            "rules": [
                {
                    "type": "field",
                    "ip": ["geoip:private"],
                    "outboundTag": "blocked"
                }
            ]
        }
    }


async def write_xray_config(server_core, config_path=None):
    """Read current device records from SQLite and write Xray JSON config."""
    clients = await server_core.get_active_vless_clients()
    config = build_xray_config(clients)

    target = Path(
        config_path or os.getenv("XRAY_CONFIG_PATH", "xray_config.json")
    )
    target.parent.mkdir(parents=True, exist_ok=True)

    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(
        json.dumps(config, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    temporary.replace(target)

    return {
        "path": str(target),
        "client_count": len(config["inbounds"][0]["settings"]["clients"]),
        "listen_port": config["inbounds"][0]["port"]
    }
