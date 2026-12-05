"""BotHost entrypoint: runs bot.py and starts backups after DB initialization."""

import os
import signal
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path

import telebot

from backup import start_backup_service


BASE_DIR = Path(__file__).resolve().parent
BOT_FILE = BASE_DIR / "bot.py"
DB_FILE = BASE_DIR / "bot.db"

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "7102362294"))

child = None
stopping = False
backup_thread = None


def stop_handler(signum, frame):
    global stopping
    stopping = True

    if child is not None and child.poll() is None:
        print("[RUNNER] Останавливаю основной бот...", flush=True)
        child.terminate()


def database_is_ready():
    """Проверяет существование базы и таблицы users, не создавая новую базу."""
    if not DB_FILE.is_file() or DB_FILE.stat().st_size == 0:
        return False

    try:
        uri = DB_FILE.as_uri() + "?mode=ro"
        with sqlite3.connect(uri, uri=True, timeout=5) as connection:
            result = connection.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name='users'"
            ).fetchone()
            return result is not None
    except sqlite3.Error:
        return False


def wait_for_database():
    """Ждёт создания базы основным ботом."""
    print(
        f"[RUNNER] Жду инициализации базы данных: {DB_FILE}",
        flush=True,
    )

    last_message = time.monotonic()

    while not stopping:
        if child is None or child.poll() is not None:
            print(
                "[RUNNER] Основной бот завершился до создания базы.",
                flush=True,
            )
            return False

        if database_is_ready():
            print(
                "[RUNNER] База данных найдена, таблица users доступна.",
                flush=True,
            )
            return True

        if time.monotonic() - last_message >= 30:
            print(
                "[RUNNER] База ещё не готова. Продолжаю ожидание.",
                flush=True,
            )
            last_message = time.monotonic()

        time.sleep(1)

    return False


def main():
    global child, backup_thread

    if not BOT_TOKEN:
        raise RuntimeError("Не найдена переменная окружения BOT_TOKEN")

    if not BOT_FILE.is_file():
        raise RuntimeError(f"Не найден основной файл бота: {BOT_FILE}")

    os.chdir(BASE_DIR)
    notifier = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

    signal.signal(signal.SIGTERM, stop_handler)
    signal.signal(signal.SIGINT, stop_handler)

    while not stopping:
        print("[RUNNER] Запускаю основной bot.py", flush=True)

        child = subprocess.Popen(
            [sys.executable, str(BOT_FILE)],
            cwd=str(BASE_DIR),
        )

        # Сначала основной бот создаёт базу, затем включается резервирование.
        if backup_thread is None:
            if wait_for_database() and not stopping:
                print(
                    "[RUNNER] Запускаю службу резервного копирования.",
                    flush=True,
                )
                backup_thread = start_backup_service(
                    notifier,
                    ADMIN_ID,
                    str(DB_FILE),
                )

        while not stopping and child.poll() is None:
            time.sleep(2)

        if stopping:
            break

        code = child.returncode
        print(
            f"[RUNNER] bot.py завершился с кодом {code}. "
            "Повторный запуск через 5 секунд.",
            flush=True,
        )
        time.sleep(5)

    if child is not None and child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()

    print("[RUNNER] Работа завершена.", flush=True)


if __name__ == "__main__":
    main()
