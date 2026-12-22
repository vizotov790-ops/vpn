
import os


class Config:
    BOT_TOKEN = os.getenv("BOT_TOKEN", "")

    WEBHOOK_URL = os.getenv(
        "RENDER_EXTERNAL_URL", ""
    )

    WEBHOOK_SECRET = os.getenv(
        "WEBHOOK_SECRET", ""
    )

    # Telegram ID администраторов
    ADMIN_IDS = [
        int(value.strip())
        for value in os.getenv("ADMIN_IDS", "").split(",")
        if value.strip().isdigit()
    ]

    # Контакт для покупки подписки
    SUPPORT_USERNAME = "fuckanomalsky"

    APP_NAME = "NeVPNbot"
    VERSION = "2.0 SUBSCRIPTION SYSTEM"

    DATABASE = "database/nevpn.db"

    @classmethod
    def validate(cls):
        if not cls.BOT_TOKEN:
            raise RuntimeError("BOT_TOKEN is missing")

        if not cls.WEBHOOK_SECRET:
            raise RuntimeError("WEBHOOK_SECRET is missing")

        if not cls.WEBHOOK_URL:
            raise RuntimeError("RENDER_EXTERNAL_URL is missing")


config = Config()
