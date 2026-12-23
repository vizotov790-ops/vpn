import os


class Config:
    BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

    ADMIN_IDS = [
        int(value.strip())
        for value in os.getenv("ADMIN_IDS", "").split(",")
        if value.strip().isdigit()
    ]

    SUPPORT_USERNAME = os.getenv(
        "SUPPORT_USERNAME",
        "fuckanomalsky"
    ).lstrip("@")

    APP_NAME = "NeVPNbot CLOUD"
    VERSION = "4.0 ASTRA REALITY"

    DATABASE = os.getenv(
        "DATABASE_PATH",
        "database/nevpn.db"
    )

    # VLESS Reality
    VLESS_SERVER = os.getenv("VLESS_SERVER", "").strip()
    VLESS_PORT = int(os.getenv("VLESS_PORT", "443"))
    VLESS_PUBLIC_KEY = os.getenv(
        "VLESS_PUBLIC_KEY",
        ""
    ).strip()
    VLESS_SHORT_ID = os.getenv(
        "VLESS_SHORT_ID",
        ""
    ).strip()
    VLESS_SNI = os.getenv(
        "VLESS_SNI",
        ""
    ).strip()
    VLESS_FLOW = "xtls-rprx-vision"
    VLESS_FINGERPRINT = "chrome"

    # Синхронизация с ноутбуком
    XRAY_SYNC_TOKEN = os.getenv(
        "XRAY_SYNC_TOKEN",
        ""
    ).strip()


config = Config()
