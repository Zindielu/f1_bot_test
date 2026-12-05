"""BotHost entrypoint: runs the existing bot.py unchanged plus backup worker."""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import telebot

from backup import start_backup_service

BASE_DIR = Path(__file__).resolve().parent
BOT_FILE = BASE_DIR / "bot.py"
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "7102362294"))
DB_FILE = os.getenv("DB_FILE", "bot.db")

child = None
stopping = False


def stop_handler(signum, frame):
    global stopping
    stopping = True
    if child is not None and child.poll() is None:
        print("[RUNNER] Останавливаю основной бот...")
        child.terminate()


signal.signal(signal.SIGTERM, stop_handler)
signal.signal(signal.SIGINT, stop_handler)


def main():
    global child
    if not BOT_TOKEN:
        raise RuntimeError("Не найдена переменная окружения BOT_TOKEN")
    if not BOT_FILE.exists():
        raise RuntimeError(f"Не найден основной файл бота: {BOT_FILE}")

    os.chdir(BASE_DIR)
    notifier = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

    print("[RUNNER] Запускаю автоматическое резервное копирование")
    start_backup_service(notifier, ADMIN_ID, DB_FILE)

    while not stopping:
        print("[RUNNER] Запускаю основной bot.py")
        child = subprocess.Popen([sys.executable, str(BOT_FILE)], cwd=str(BASE_DIR))
        while not stopping and child.poll() is None:
            time.sleep(2)

        if stopping:
            break

        code = child.returncode
        print(f"[RUNNER] bot.py завершился с кодом {code}; повторный запуск через 5 секунд")
        time.sleep(5)

    if child is not None and child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
    print("[RUNNER] Работа завершена")


if __name__ == "__main__":
    main()
