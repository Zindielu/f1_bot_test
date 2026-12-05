"""Automatic SQLite backups for the F1 Telegram bot.

Import start_backup_service() from bot.py and call it once after init_db().
Google Drive credentials are supplied through BotHost environment variables:
  GOOGLE_SERVICE_ACCOUNT_JSON  - complete service-account JSON, one-line is fine
  GOOGLE_DRIVE_FOLDER_ID       - ID of the destination Drive folder
"""

import json
import os
import shutil
import sqlite3
import tempfile
import threading
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path


BACKUP_INTERVAL_SECONDS = max(3600, int(os.getenv("BACKUP_INTERVAL_HOURS", "6")) * 3600)
KEEP_BACKUPS = max(2, int(os.getenv("BACKUP_KEEP_COUNT", "30")))
DROP_ALERT_MINIMUM = max(1, int(os.getenv("BACKUP_DROP_ALERT_MINIMUM", "3")))
DROP_ALERT_PERCENT = max(1, int(os.getenv("BACKUP_DROP_ALERT_PERCENT", "20")))
LOCAL_BACKUP_DIR = Path(os.getenv("BACKUP_LOCAL_DIR", "backups"))
DRIVE_SCOPE = ["https://www.googleapis.com/auth/drive"]
_drive_setup_warned = False
_success_notice_sent = False


class BackupError(Exception):
    pass


def _notify(bot, admin_id, message):
    try:
        bot.send_message(admin_id, message)
    except Exception as exc:
        print(f"[BACKUP] Не удалось отправить сообщение администратору: {exc}")


def _snapshot_database(db_file, output_path):
    source_path = Path(db_file).resolve()
    if not source_path.exists():
        raise BackupError(f"Файл базы данных не найден: {source_path}")

    source = sqlite3.connect(str(source_path), timeout=30)
    target = sqlite3.connect(str(output_path))
    try:
        source.backup(target)
        check = target.execute("PRAGMA integrity_check").fetchone()
        if not check or check[0] != "ok":
            raise BackupError(f"Проверка SQLite не пройдена: {check[0] if check else 'нет ответа'}")
        tables = {row[0] for row in target.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "users" not in tables:
            raise BackupError("В копии базы нет таблицы users")
        total_users = target.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        subscribers = target.execute(
            "SELECT COUNT(*) FROM users WHERE COALESCE(is_subscribed, 0)=1"
        ).fetchone()[0]
        return int(total_users), int(subscribers)
    finally:
        target.close()
        source.close()


def _drive_service():
    raw_credentials = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    folder_id = os.getenv("GOOGLE_DRIVE_FOLDER_ID", "").strip()
    if not raw_credentials or not folder_id:
        return None, None

    try:
        from google.oauth2.service_account import Credentials
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise BackupError(
            "Не установлены Google Drive зависимости. Добавь google-api-python-client и google-auth в requirements.txt"
        ) from exc

    try:
        info = json.loads(raw_credentials)
        credentials = Credentials.from_service_account_info(info, scopes=DRIVE_SCOPE)
        service = build("drive", "v3", credentials=credentials, cache_discovery=False)
        return service, folder_id
    except Exception as exc:
        raise BackupError(f"Не удалось подключить Google Drive: {exc}") from exc


def _list_drive_backups(service, folder_id):
    response = service.files().list(
        q=f"'{folder_id}' in parents and trashed=false and name contains 'f1_bot_backup_'",
        orderBy="createdTime desc",
        pageSize=100,
        fields="files(id,name,createdTime,appProperties)",
        supportsAllDrives=True,
        includeItemsFromAllDrives=True,
    ).execute()
    return response.get("files", [])


def _previous_drive_counts(service, folder_id):
    """Read the latest backup counts so drop detection survives bot restarts."""
    files = _list_drive_backups(service, folder_id)
    if not files:
        return None, None
    properties = files[0].get("appProperties", {})
    try:
        return int(properties["total_users"]), int(properties["subscribers"])
    except (KeyError, TypeError, ValueError):
        return None, None


def _upload_to_drive(service, folder_id, archive_path, total_users, subscribers):
    from googleapiclient.http import MediaFileUpload

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_UTC")
    metadata = {
        "name": f"f1_bot_backup_{stamp}.zip",
        "parents": [folder_id],
        "appProperties": {
            "total_users": str(total_users),
            "subscribers": str(subscribers),
            "backup_format": "sqlite-backup-v1",
        },
    }
    media = MediaFileUpload(str(archive_path), mimetype="application/zip", resumable=True)
    created = service.files().create(
        body=metadata,
        media_body=media,
        fields="id,name",
        supportsAllDrives=True,
    ).execute()

    # Retention is applied only after a successful upload.
    files = _list_drive_backups(service, folder_id)
    for old_file in files[KEEP_BACKUPS:]:
        try:
            service.files().delete(fileId=old_file["id"], supportsAllDrives=True).execute()
        except Exception as exc:
            print(f"[BACKUP] Не удалось удалить старую копию {old_file.get('name')}: {exc}")
    return created, files


def _make_archive(db_file, total_users, subscribers):
    LOCAL_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_UTC")
    archive_path = LOCAL_BACKUP_DIR / f"f1_bot_backup_{stamp}.zip"
    with tempfile.TemporaryDirectory(prefix="f1_backup_") as temp_dir:
        snapshot_path = Path(temp_dir) / "bot.sqlite3"
        _snapshot_database(db_file, snapshot_path)
        metadata_path = Path(temp_dir) / "backup_info.json"
        metadata_path.write_text(
            json.dumps({
                "created_utc": datetime.now(timezone.utc).isoformat(),
                "total_users": total_users,
                "subscribers": subscribers,
                "database_file": Path(db_file).name,
            }, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.write(snapshot_path, arcname="bot.sqlite3")
            archive.write(metadata_path, arcname="backup_info.json")

    # Keep a bounded local fallback too.
    local_files = sorted(LOCAL_BACKUP_DIR.glob("f1_bot_backup_*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old_path in local_files[KEEP_BACKUPS:]:
        try:
            old_path.unlink()
        except OSError as exc:
            print(f"[BACKUP] Не удалось удалить локальную старую копию {old_path}: {exc}")
    return archive_path


def _run_one_backup(bot, admin_id, db_file, previous_counts):
    archive_path = None
    try:
        # Read counts from a consistent SQLite snapshot, not from a live query.
        with tempfile.TemporaryDirectory(prefix="f1_backup_check_") as temp_dir:
            snapshot = Path(temp_dir) / "snapshot.sqlite3"
            total_users, subscribers = _snapshot_database(db_file, snapshot)

        archive_path = _make_archive(db_file, total_users, subscribers)
        service, folder_id = _drive_service()
        baseline = previous_counts
        if service is not None:
            remote_baseline = _previous_drive_counts(service, folder_id)
            if remote_baseline[1] is not None:
                baseline = remote_baseline

        previous_total, previous_subscribers = baseline
        if previous_subscribers is not None:
            drop = previous_subscribers - subscribers
            threshold = max(DROP_ALERT_MINIMUM, int(previous_subscribers * DROP_ALERT_PERCENT / 100))
            if drop >= threshold:
                _notify(
                    bot,
                    admin_id,
                    "⚠️ <b>Внимание: уменьшилось число подписчиков!</b>\n\n"
                    f"Было: <b>{previous_subscribers}</b>\n"
                    f"Стало: <b>{subscribers}</b>\n"
                    f"Изменение: <b>−{drop}</b>\n\n"
                    "Резервная копия будет сохранена. Я не буду автоматически перезаписывать базу.",
                )
        if service is None:
            global _drive_setup_warned
            if not _drive_setup_warned:
                _notify(
                    bot,
                    admin_id,
                    "⚠️ <b>Локальная резервная копия создана</b>, но Google Drive пока не подключён.\n"
                    f"Пользователей: {total_users}; подписчиков: {subscribers}.\n"
                    "Для внешнего хранения настрой GOOGLE_SERVICE_ACCOUNT_JSON и GOOGLE_DRIVE_FOLDER_ID в BotHost.",
                )
                _drive_setup_warned = True
            print(f"[BACKUP] Local backup created: {archive_path}; Google Drive is not configured")
        else:
            created, previous_files = _upload_to_drive(
                service, folder_id, archive_path, total_users, subscribers
            )
            global _success_notice_sent
            if not _success_notice_sent:
                _notify(
                    bot,
                    admin_id,
                    "✅ <b>Автоматическое резервное копирование запущено</b>\n\n"
                    f"Пользователей: <b>{total_users}</b>\n"
                    f"Подписчиков: <b>{subscribers}</b>\n"
                    f"Первая копия: <code>{created.get('name')}</code>\n"
                    "Следующие копии будут создаваться автоматически каждые 6 часов.",
                )
                _success_notice_sent = True
            print(f"[BACKUP] Uploaded to Google Drive: {created.get('name')}")

        return total_users, subscribers
    except Exception as exc:
        message = f"❌ <b>Ошибка резервного копирования</b>\n<code>{str(exc)[:1200]}</code>"
        _notify(bot, admin_id, message)
        print(f"[BACKUP] ERROR: {exc}")
        return previous_counts


def start_backup_service(bot, admin_id, db_file="bot.db"):
    """Start a daemon that backs up immediately, then every six hours by default."""
    def worker():
        previous_counts = (None, None)
        while True:
            previous_counts = _run_one_backup(bot, admin_id, db_file, previous_counts)
            time.sleep(BACKUP_INTERVAL_SECONDS)

    thread = threading.Thread(target=worker, name="f1-database-backups", daemon=True)
    thread.start()
    return thread
