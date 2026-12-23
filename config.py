import os


class Config:
    BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
    ADMIN_IDS = [
        int(value.strip())
        for value in os.getenv("ADMIN_IDS", "").split(",")
        if value.strip().isdigit()
    ]
    SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "fuckanomalsky").lstrip("@")
    APP_NAME = "NeVPNbot CLOUD"
    VERSION = "3.0 CLOUD POLLING"
    DATABASE = os.getenv("DATABASE_PATH", "database/nevpn.db")


config = Config()
