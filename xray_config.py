
import json
import logging
import os
import tempfile

from pathlib import Path

from config import config


logger = logging.getLogger("nevpn.xray")


def build_xray_config(clients):
    private_key = os.getenv(
        "XRAY_REALITY_PRIVATE_KEY",
        ""
    ).strip()

    if not private_key:
        raise RuntimeError(
            "Не задан XRAY_REALITY_PRIVATE_KEY"
        )

    server_name = config.VLESS_SNI.strip()
    short_id = config.VLESS_SHORT_ID.strip()

    if not server_name:
        raise RuntimeError("Не задан VLESS_SNI")

    if not short_id:
        raise RuntimeError("Не задан VLESS_SHORT_ID")

    if len(short_id) % 2 != 0:
        raise RuntimeError(
            "VLESS_SHORT_ID должен иметь чётное число символов"
        )

    try:
        bytes.fromhex(short_id)
    except ValueError:
        raise RuntimeError(
            "VLESS_SHORT_ID должен содержать HEX-символы"
        )

    xray_clients = []

    for client in clients:
        if client.get("status") != "active":
            continue

        client_uuid = str(
            client.get("vless_uuid", "")
        ).strip()

        if not client_uuid:
            continue

        xray_clients.append({
            "id": client_uuid,
            "flow": "xtls-rprx-vision",
            "email": str(
                client.get("client_id", "")
            )
        })

    return {
        "log": {
            "loglevel": "warning"
        },
        "inbounds": [
            {
                "tag": "vless-reality-in",
                "listen": "0.0.0.0",
                "port": 443,
                "protocol": "vless",
                "settings": {
                    "clients": xray_clients,
                    "decryption": "none"
                },
                "streamSettings": {
                    "network": "raw",
                    "security": "reality",
                    "realitySettings": {
                        "show": False,
                        "dest": server_name + ":443",
                        "xver": 0,
                        "serverNames": [
                            server_name
                        ],
                        "privateKey": private_key,
                        "shortIds": [
                            short_id
                        ]
                    }
                },
                "sniffing": {
                    "enabled": True,
                    "destOverride": [
                        "http",
                        "tls",
                        "quic"
                    ]
                }
            }
        ],
        "outbounds": [
            {
                "tag": "direct",
                "protocol": "freedom"
            },
            {
                "tag": "block",
                "protocol": "blackhole"
            }
        ],
        "routing": {
            "domainStrategy": "AsIs",
            "rules": [
                {
                    "type": "field",
                    "ip": [
                        "geoip:private"
                    ],
                    "outboundTag": "block"
                }
            ]
        }
    }


def write_xray_config(
    server_core,
    config_path=None
):
    if config_path is None:
        config_path = os.getenv(
            "XRAY_CONFIG_PATH",
            "xray_config.json"
        )

    config_path = Path(config_path)
    config_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    clients = server_core.get_active_vless_clients()

    data = build_xray_config(clients)

    temporary_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(config_path.parent),
            delete=False
        ) as file:
            json.dump(
                data,
                file,
                ensure_ascii=False,
                indent=2
            )
            file.flush()
            os.fsync(file.fileno())
            temporary_path = file.name

        os.replace(
            temporary_path,
            config_path
        )

    except Exception:
        if temporary_path and os.path.exists(
            temporary_path
        ):
            os.remove(temporary_path)
        raise

    logger.info(
        "Xray config updated: %s active clients",
        len(data["inbounds"][0]["settings"]["clients"])
    )

    return str(config_path)
