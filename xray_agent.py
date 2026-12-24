
import hashlib
import json
import logging
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from xray_config import build_xray_config


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("NeVPN.XrayAgent")


RENDER_URL = os.getenv(
    "RENDER_BASE_URL",
    ""
).strip().rstrip("/")

SYNC_TOKEN = os.getenv(
    "XRAY_SYNC_TOKEN",
    ""
).strip()

XRAY_EXE = Path(
    os.getenv("XRAY_EXE", "xray.exe")
)

CONFIG_PATH = Path(
    os.getenv("XRAY_CONFIG_PATH", "xray_config.json")
)

POLL_INTERVAL = max(
    15,
    int(os.getenv("XRAY_POLL_INTERVAL", "30"))
)


class XrayAgent:

    def __init__(self):
        self.process = None
        self.last_hash = None

    def check_settings(self):
        required = {
            "RENDER_BASE_URL": RENDER_URL,
            "XRAY_SYNC_TOKEN": SYNC_TOKEN,
            "XRAY_REALITY_PRIVATE_KEY": os.getenv(
                "XRAY_REALITY_PRIVATE_KEY", ""
            ).strip(),
            "VLESS_SNI": os.getenv(
                "VLESS_SNI", ""
            ).strip(),
            "VLESS_SHORT_ID": os.getenv(
                "VLESS_SHORT_ID", ""
            ).strip(),
        }

        missing = [
            name
            for name, value in required.items()
            if not value
        ]

        if missing:
            raise RuntimeError(
                "Не заданы настройки: "
                + ", ".join(missing)
            )

        if not XRAY_EXE.is_file():
            raise FileNotFoundError(
                f"Не найден Xray: {XRAY_EXE}"
            )

    def fetch_clients(self):
        url = (
            RENDER_URL
            + "/internal/xray/clients"
        )

        request = urllib.request.Request(
            url,
            headers={
                "Authorization": "Bearer " + SYNC_TOKEN,
                "Accept": "application/json",
                "User-Agent": "NeVPN-Xray-Agent/4.0"
            },
            method="GET"
        )

        with urllib.request.urlopen(
            request,
            timeout=20
        ) as response:
            data = json.loads(
                response.read().decode("utf-8")
            )

        if data.get("status") != "ok":
            raise RuntimeError(
                "Render вернул неизвестный статус"
            )

        clients = data.get("clients")

        if not isinstance(clients, list):
            raise RuntimeError(
                "Некорректный список клиентов"
            )

        return clients

    def make_config(self, clients):
        config_data = build_xray_config(clients)

        return json.dumps(
            config_data,
            ensure_ascii=False,
            indent=2
        )

    def save_config(self, content):
        CONFIG_PATH.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        temporary_path = CONFIG_PATH.with_suffix(
            CONFIG_PATH.suffix + ".tmp"
        )

        temporary_path.write_text(
            content,
            encoding="utf-8"
        )

        os.replace(
            temporary_path,
            CONFIG_PATH
        )

    def config_hash(self, content):
        return hashlib.sha256(
            content.encode("utf-8")
        ).hexdigest()

    def test_config(self):
        result = subprocess.run(
            [
                str(XRAY_EXE),
                "run",
                "-test",
                "-config",
                str(CONFIG_PATH.resolve())
            ],
            capture_output=True,
            text=True,
            timeout=30
        )

        if result.returncode != 0:
            logger.error(
                "Xray config test failed: %s",
                result.stderr[-2000:]
            )
            return False

        return True

    def stop_xray(self):
        if self.process is None:
            return

        if self.process.poll() is None:
            logger.info("Останавливаю управляемый Xray")

            self.process.terminate()

            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)

        self.process = None

    def start_xray(self):
        logger.info("Запускаю Xray")

        self.process = subprocess.Popen(
            [
                str(XRAY_EXE),
                "run",
                "-config",
                str(CONFIG_PATH.resolve())
            ],
            cwd=str(XRAY_EXE.resolve().parent),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )

        time.sleep(2)

        if self.process.poll() is not None:
            self.process = None
            raise RuntimeError(
                "Xray завершился сразу после запуска. "
                "Проверь конфигурацию и журнал Xray."
            )

        logger.info("Xray запущен")

    def update(self):
        clients = self.fetch_clients()
        content = self.make_config(clients)
        current_hash = self.config_hash(content)

        if current_hash == self.last_hash:
            if self.process is None or self.process.poll() is not None:
                self.start_xray()
            return

        self.save_config(content)

        if not self.test_config():
            raise RuntimeError(
                "Новая конфигурация Xray не прошла проверку"
            )

        self.stop_xray()
        self.start_xray()

        self.last_hash = current_hash

        logger.info(
            "Конфигурация обновлена. Активных клиентов: %s",
            len(clients)
        )

    def run(self):
        self.check_settings()

        logger.info("NeVPN Xray Agent запущен")

        try:
            while True:
                try:
                    self.update()

                except (
                    urllib.error.URLError,
                    TimeoutError,
                    RuntimeError,
                    OSError,
                    ValueError
                ) as error:
                    logger.error(
                        "Ошибка обновления: %s",
                        error
                    )

                time.sleep(POLL_INTERVAL)

        except KeyboardInterrupt:
            logger.info("Остановка агента")

        finally:
            self.stop_xray()


if __name__ == "__main__":
    try:
        XrayAgent().run()
    except Exception as error:
        logger.critical(
            "Агент не запущен: %s",
            error
        )
        sys.exit(1)
