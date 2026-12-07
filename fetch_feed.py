"""Скачивание и фиксация версии фида (задание 1, п. 1).

    python3 fetch_feed.py                         # скачать зафиксированную версию из релиза команды -> data/ru-spb-feed.zip и проверить SHA-256
    python3 fetch_feed.py --record data/ru-spb-feed.zip   # только посчитать SHA-256 уже имеющегося файла
    python3 fetch_feed.py --verify                # проверить, что файл совпадает с записью в FEED_VERSION.md

ВАЖНО: ссылка latest у источника обновляется примерно дважды в сутки, поэтому ВСЯ команда работает с одним и тем же файлом —
копией в релизе репозитория (в git сам файл не лежит). SHA-256 записан в data/FEED_VERSION.md.
"""
import argparse
import datetime as dt
import hashlib
import re
import sys
import urllib.request
from pathlib import Path

SOURCE_URL = "https://github.com/deevroman/ru-gtfs/releases/download/latest/ru-spb-feed.zip"   # исходный источник (меняется 2 раза в сутки)
URL = "https://github.com/KonstantinShabaev/MathMod_project2/releases/download/feed-2026-12-06/ru-spb-feed.zip"   # зафиксированная версия команды
RELEASES = "https://github.com/deevroman/ru-gtfs/releases"
DEFAULT = Path("data/ru-spb-feed.zip")
VERSION_FILE = Path("data/FEED_VERSION.md")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_version(path: Path, last_modified: str | None) -> None:
    VERSION_FILE.parent.mkdir(parents=True, exist_ok=True)
    VERSION_FILE.write_text(
        "# Версия фида\n\n"
        f"- Файл: `{path.name}`\n"
        f"- Получен (UTC): {dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M:%S}\n"
        f"- Last-Modified источника: {last_modified or 'неизвестно'}\n"
        f"- Размер: {path.stat().st_size} байт\n"
        f"- SHA-256: `{sha256(path)}`\n"
        f"- Ссылка на источник: {SOURCE_URL}\n"
        f"- Копия для команды (релиз): {URL}\n"
        f"- Выпуски: {RELEASES}\n\n"
        "Сам файл хранится вне git; все результаты считаются только на файле с этой контрольной суммой.\n",
        encoding="utf-8",
    )


def verify(path: Path) -> bool:
    text = VERSION_FILE.read_text(encoding="utf-8")
    expected = re.search(r"SHA-256: `([0-9a-f]{64})`", text).group(1)
    actual = sha256(path)
    print(f"ожидается {expected}\nполучено  {actual}\n{'СОВПАДАЕТ' if actual == expected else 'НЕ СОВПАДАЕТ'}")
    return actual == expected


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, default=DEFAULT)
    p.add_argument("--record", type=Path, help="не скачивать, а записать версию указанного файла")
    p.add_argument("--verify", action="store_true", help="сверить файл с FEED_VERSION.md")
    a = p.parse_args()
    if a.verify:
        sys.exit(0 if verify(a.out) else 1)
    if a.record:
        write_version(a.record, None)
        print(f"Записано в {VERSION_FILE}")
        return
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(URL, timeout=300) as response, a.out.open("wb") as f:
        last_modified = response.headers.get("Last-Modified")
        while chunk := response.read(1 << 20):
            f.write(chunk)
    print(f"Скачано: {a.out} ({a.out.stat().st_size} байт)")
    if not verify(a.out):
        sys.exit("Контрольная сумма не совпала с data/FEED_VERSION.md")


if __name__ == "__main__":
    main()
