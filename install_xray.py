#!/usr/bin/env python3
"""Download and install the official XTLS/Xray-core release for Linux."""

import hashlib
import json
import os
import platform
import re
import shutil
import stat
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

REPOSITORY_API = "https://api.github.com/repos/XTLS/Xray-core/releases/latest"
PROJECT_DIR = Path(__file__).resolve().parent
INSTALL_PATH = PROJECT_DIR / "xray"
USER_AGENT = "NeVPN-Xray-Installer/1.2"
GEOIP_PATH = PROJECT_DIR / "geoip.dat"
GEOSITE_PATH = PROJECT_DIR / "geosite.dat"


def request_bytes(url: str) -> bytes:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        return response.read()


def linux_asset_name() -> str:
    if sys.platform != "linux":
        raise RuntimeError(f"Ожидался Linux, обнаружено: {sys.platform}")

    machine = platform.machine().lower()
    if machine in ("x86_64", "amd64"):
        return "Xray-linux-64.zip"
    if machine in ("aarch64", "arm64"):
        return "Xray-linux-arm64-v8a.zip"

    raise RuntimeError(
        f"Архитектура {machine!r} не поддерживается. "
        "Поддерживаются x86_64 и aarch64."
    )


def read_expected_sha256(checksum_text: str, archive_name: str) -> str:
    """Accept common .dgst formats, including 'SHA2-256 (file) = <digest>'."""
    matching_lines = [
        line for line in checksum_text.splitlines()
        if archive_name.lower() in line.lower()
    ]

    for line in matching_lines:
        digests = re.findall(r"(?i)\b[0-9a-f]{64}\b", line)
        if len(digests) == 1:
            return digests[0].lower()

    # Some .dgst files contain only one checksum without the archive filename.
    all_digests = re.findall(r"(?i)\b[0-9a-f]{64}\b", checksum_text)
    unique_digests = sorted(set(value.lower() for value in all_digests))
    if len(unique_digests) == 1:
        return unique_digests[0]

    raise RuntimeError(
        "Не удалось однозначно извлечь SHA-256 из .dgst. "
        "Установка остановлена ради безопасности."
    )


def main() -> None:
    archive_name = linux_asset_name()
    print(f"[Xray] Архитектура: {platform.machine()}")
    print("[Xray] Получаю сведения об официальном релизе...")

    release = json.loads(request_bytes(REPOSITORY_API).decode("utf-8"))
    tag = release.get("tag_name")
    if not tag:
        raise RuntimeError("GitHub не вернул tag_name последнего релиза.")

    assets = {
        item.get("name"): item.get("browser_download_url")
        for item in release.get("assets", [])
    }
    archive_url = assets.get(archive_name)
    checksum_url = assets.get(archive_name + ".dgst")

    if not archive_url or not checksum_url:
        raise RuntimeError(
            f"В релизе {tag} отсутствует {archive_name} "
            "или файл контрольной суммы .dgst."
        )

    print(f"[Xray] Скачиваю Xray {tag}...")
    archive = request_bytes(archive_url)
    checksum_text = request_bytes(checksum_url).decode("utf-8", errors="replace")

    expected = read_expected_sha256(checksum_text, archive_name)
    actual = hashlib.sha256(archive).hexdigest().lower()

    if actual != expected:
        raise RuntimeError(
            "Проверка SHA-256 не пройдена. Архив не будет установлен."
        )

    print("[Xray] SHA-256 подтверждён. Распаковываю...")
    temporary = PROJECT_DIR / ".xray_install_tmp"
    if temporary.exists():
        shutil.rmtree(temporary)
    temporary.mkdir(parents=True)

    try:
        archive_path = temporary / archive_name
        archive_path.write_bytes(archive)

        with zipfile.ZipFile(archive_path) as bundle:
            member = next(
                (
                    name for name in bundle.namelist()
                    if Path(name).name == "xray" and not name.endswith("/")
                ),
                None,
            )
            if member is None:
                raise RuntimeError("В архиве не найден исполняемый файл xray.")

            extracted = temporary / "xray"
            extracted.write_bytes(bundle.read(member))

            # Xray routing rules such as geoip:private require geoip.dat.
            # Install both official databases when present in the same archive.
            database_members = {
                Path(name).name: name
                for name in bundle.namelist()
                if Path(name).name in ("geoip.dat", "geosite.dat")
                and not name.endswith("/")
            }
            if "geoip.dat" not in database_members:
                raise RuntimeError(
                    "В официальном архиве отсутствует geoip.dat; "
                    "Xray не будет установлен без обязательной базы GeoIP."
                )
            (temporary / "geoip.dat").write_bytes(
                bundle.read(database_members["geoip.dat"])
            )
            if "geosite.dat" in database_members:
                (temporary / "geosite.dat").write_bytes(
                    bundle.read(database_members["geosite.dat"])
                )

        if extracted.stat().st_size == 0:
            raise RuntimeError("Получен пустой файл Xray.")

        extracted.chmod(
            extracted.stat().st_mode
            | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
        )
        os.replace(extracted, INSTALL_PATH)
        os.replace(temporary / "geoip.dat", GEOIP_PATH)
        if (temporary / "geosite.dat").exists():
            os.replace(temporary / "geosite.dat", GEOSITE_PATH)
    finally:
        shutil.rmtree(temporary, ignore_errors=True)

    print(f"[Xray] Установлен: {INSTALL_PATH}")
    print(f"[Xray] GeoIP установлен: {GEOIP_PATH}")
    if GEOSITE_PATH.exists():
        print(f"[Xray] GeoSite установлен: {GEOSITE_PATH}")
    print("[Xray] Установка, базы данных и проверка контрольной суммы завершены.")


if __name__ == "__main__":
    try:
        main()
    except (
        urllib.error.URLError, zipfile.BadZipFile, OSError,
        RuntimeError, ValueError, json.JSONDecodeError
    ) as exc:
        print(f"[Xray] ОШИБКА: {exc}", file=sys.stderr)
        raise SystemExit(1)
