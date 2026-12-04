import os
import sqlite3
import threading
import time
from datetime import datetime, timedelta

import pytz
import telebot
from telebot import types


# ============================================================
# НАСТРОЙКИ
# ============================================================

# Вставь сюда НОВЫЙ токен бота от BotFather.
BOT_TOKEN = os.getenv("BOT_TOKEN", "PASTE_NEW_BOT_TOKEN_HERE")

# ID администратора.
ADMIN_ID = 7102362294

TIMEZONE = pytz.timezone("Europe/Moscow")
DB_FILE = "bot.db"


# ============================================================
# ДАННЫЕ F1
# ============================================================

PILOTS = [
    "Макс Ферстаппен",
    "Исаак Хаджар",
    "Ландо Норрис",
    "Оскар Пиастри",
    "Шарль Леклер",
    "Льюис Хэмилтон",
    "Джордж Расселл",
    "Кими Антонелли",
    "Фернандо Алонсо",
    "Лэнс Стролл",
    "Пьер Гасли",
    "Франко Колапинто",
    "Александр Албон",
    "Карлос Сайнс",
    "Лиам Лоусон",
    "Арвид Линдблад",
    "Эстебан Окон",
    "Оливер Берман",
    "Нико Хюлькенберг",
    "Габриэль Бортолето",
    "Серхио Перес",
    "Валттери Боттас",
]

TEAMS = [
    "Red Bull Racing",
    "McLaren",
    "Ferrari",
    "Mercedes",
    "Aston Martin",
    "Alpine",
    "Williams",
    "Racing Bulls",
    "Haas",
    "Audi",
    "Cadillac",
]

WEEKENDS = {
    "qatar": {
        "name": "🇶🇦 Гран-при Катара",
        "short_name": "Катар",
        "events": [
            ("Практика 1", datetime(2026, 11, 27, 16, 30)),
            ("Практика 2", datetime(2026, 11, 27, 20, 0)),
            ("Практика 3", datetime(2026, 11, 28, 17, 30)),
            ("Квалификация", datetime(2026, 11, 28, 21, 0)),
            ("🏁 Гонка", datetime(2026, 11, 29, 19, 0)),
        ],
    },
    "abu_dhabi": {
        "name": "🇦🇪 Гран-при Абу-Даби",
        "short_name": "Абу-Даби",
        "events": [
            ("Практика 1", datetime(2026, 12, 4, 12, 30)),
            ("Практика 2", datetime(2026, 12, 4, 16, 0)),
            ("Практика 3", datetime(2026, 12, 5, 13, 30)),
            ("Квалификация", datetime(2026, 12, 5, 17, 0)),
            ("🏁 Гонка", datetime(2026, 12, 6, 16, 0)),
        ],
    },
}


# ============================================================
# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
# ============================================================

def get_now():
    """Текущее время по Москве."""
    return datetime.now(TIMEZONE)


def format_datetime(dt):
    return dt.strftime("%d.%m.%Y в %H:%M МСК")


def make_aware(dt):
    return TIMEZONE.localize(dt)


def get_all_events():
    """Все события календаря в хронологическом порядке."""
    events = []

    for weekend_id, weekend in WEEKENDS.items():
        for event_name, dt in weekend["events"]:
            events.append({
                "weekend_id": weekend_id,
                "weekend_name": weekend["name"],
                "event_name": event_name,
                "datetime": make_aware(dt),
            })

    events.sort(key=lambda x: x["datetime"])
    return events


def get_next_event():
    now = get_now()

    for event in get_all_events():
        if event["datetime"] >= now:
            return event

    return None


def get_next_race():
    now = get_now()

    for weekend_id, weekend in WEEKENDS.items():
        for event_name, dt in weekend["events"]:
            if "Гонка" in event_name:
                race_dt = make_aware(dt)

                if race_dt >= now:
                    return {
                        "weekend_id": weekend_id,
                        "weekend_name": weekend["name"],
                        "event_name": event_name,
                        "datetime": race_dt,
                    }

    return None


def format_timedelta(delta):
    total_seconds = max(0, int(delta.total_seconds()))

    days, remainder = divmod(total_seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, _ = divmod(remainder, 60)

    parts = []

    if days:
        parts.append(f"{days} д.")
    if hours:
        parts.append(f"{hours} ч.")
    if minutes or not parts:
        parts.append(f"{minutes} мин.")

    return " ".join(parts)


# ============================================================
# БАЗА ДАННЫХ
# ============================================================

db_lock = threading.Lock()


def get_db():
    connection = sqlite3.connect(DB_FILE, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    with db_lock:
        connection = get_db()
        cursor = connection.cursor()

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                chat_id INTEGER PRIMARY KEY,
                is_subscribed INTEGER DEFAULT 0,
                favorite_pilot TEXT,
                favorite_team TEXT
            )
            """
        )

        connection.commit()
        connection.close()


def add_user(chat_id):
    with db_lock:
        connection = get_db()
        connection.execute(
            """
            INSERT OR IGNORE INTO users
            (chat_id, is_subscribed, favorite_pilot, favorite_team)
            VALUES (?, 0, NULL, NULL)
            """,
            (chat_id,),
        )
        connection.commit()
        connection.close()


def get_user_data(chat_id):
    add_user(chat_id)

    with db_lock:
        connection = get_db()
        row = connection.execute(
            """
            SELECT chat_id, is_subscribed, favorite_pilot, favorite_team
            FROM users
            WHERE chat_id = ?
            """,
            (chat_id,),
        ).fetchone()
        connection.close()

    return row


def set_subscription(chat_id, value):
    add_user(chat_id)

    with db_lock:
        connection = get_db()
        connection.execute(
            "UPDATE users SET is_subscribed = ? WHERE chat_id = ?",
            (1 if value else 0, chat_id),
        )
        connection.commit()
        connection.close()


def set_pilot(chat_id, pilot):
    add_user(chat_id)

    with db_lock:
        connection = get_db()
        connection.execute(
            "UPDATE users SET favorite_pilot = ? WHERE chat_id = ?",
            (pilot, chat_id),
        )
        connection.commit()
        connection.close()


def set_team(chat_id, team):
    add_user(chat_id)

    with db_lock:
        connection = get_db()
        connection.execute(
            "UPDATE users SET favorite_team = ? WHERE chat_id = ?",
            (team, chat_id),
        )
        connection.commit()
        connection.close()


def get_subscribers():
    with db_lock:
        connection = get_db()
        rows = connection.execute(
            "SELECT chat_id FROM users WHERE is_subscribed = 1"
        ).fetchall()
        connection.close()

    return [row["chat_id"] for row in rows]


def get_all_users():
    with db_lock:
        connection = get_db()
        rows = connection.execute("SELECT chat_id FROM users").fetchall()
        connection.close()

    return [row["chat_id"] for row in rows]


# ============================================================
# КЛАВИАТУРЫ
# ============================================================

def get_start_keyboard():
    keyboard = types.ReplyKeyboardMarkup(resize_keyboard=True)
    keyboard.add(types.KeyboardButton("🚀 Поехали!"))
    return keyboard


def get_main_keyboard(chat_id=None):
    keyboard = types.ReplyKeyboardMarkup(resize_keyboard=True)

    keyboard.row("⏱ Ближайшая сессия", "📅 Все сессии")
    keyboard.row("🔔 Подписка", "⭐ Избранное")
    keyboard.row("💬 Обратная связь")

    return keyboard


def get_weekend_keyboard():
    keyboard = types.InlineKeyboardMarkup()

    for weekend_id, weekend in WEEKENDS.items():
        keyboard.add(
            types.InlineKeyboardButton(
                weekend["name"],
                callback_data=f"weekend_{weekend_id}",
            )
        )

    keyboard.add(
        types.InlineKeyboardButton(
            "⬅️ Назад",
            callback_data="back_main",
        )
    )

    return keyboard


def get_subscription_keyboard(chat_id):
    user = get_user_data(chat_id)

    keyboard = types.InlineKeyboardMarkup()

    if user["is_subscribed"]:
        keyboard.add(
            types.InlineKeyboardButton(
                "🔕 Отписаться",
                callback_data="unsubscribe",
            )
        )
    else:
        keyboard.add(
            types.InlineKeyboardButton(
                "🔔 Подписаться",
                callback_data="subscribe",
            )
        )

    keyboard.add(
        types.InlineKeyboardButton(
            "⬅️ Назад",
            callback_data="back_main",
        )
    )

    return keyboard


def get_favorites_keyboard():
    keyboard = types.InlineKeyboardMarkup()

    keyboard.add(
        types.InlineKeyboardButton(
            "🏎 Выбрать пилота",
            callback_data="favorite_pilot",
        )
    )

    keyboard.add(
        types.InlineKeyboardButton(
            "🏁 Выбрать команду",
            callback_data="favorite_team",
        )
    )

    keyboard.add(
        types.InlineKeyboardButton(
            "⬅️ Назад",
            callback_data="back_main",
        )
    )

    return keyboard


def get_pilot_keyboard():
    keyboard = types.InlineKeyboardMarkup(row_width=2)

    for index, pilot in enumerate(PILOTS):
        keyboard.add(
            types.InlineKeyboardButton(
                pilot,
                callback_data=f"pilot_{index}",
            )
        )

    keyboard.add(
        types.InlineKeyboardButton(
            "⬅️ Назад",
            callback_data="favorites",
        )
    )

    return keyboard


def get_team_keyboard():
    keyboard = types.InlineKeyboardMarkup(row_width=2)

    for index, team in enumerate(TEAMS):
        keyboard.add(
            types.InlineKeyboardButton(
                team,
                callback_data=f"team_{index}",
            )
        )

    keyboard.add(
        types.InlineKeyboardButton(
            "⬅️ Назад",
            callback_data="favorites",
        )
    )

    return keyboard


# ============================================================
# ТЕКСТОВЫЕ ЭКРАНЫ
# ============================================================

def get_start_text():
    return (
        "🏁 Привет!\n\n"
        "Я бот-напоминалка Формулы-1.\n"
        "Все времена указаны по МСК.\n\n"
        "Я помогу не пропустить практики, спринты, квалификации и гонки."
    )


def get_next_event_text():
    event = get_next_event()

    if not event:
        return (
            "🏁 Все запланированные сессии сезона закончились.\n\n"
            "Когда появится новый календарь, его можно будет добавить сюда."
        )

    now = get_now()
    delta = event["datetime"] - now

    return (
        f"⏱ <b>Ближайшая сессия</b>\n\n"
        f"🏎 {event['weekend_name']}\n"
        f"📌 Сессия: {event['event_name']}\n"
        f"🗓 {format_datetime(event['datetime'])}\n\n"
        f"Осталось: <b>{format_timedelta(delta)}</b>"
    )


def get_race_text():
    """Текст о ближайшей сессии, а не только о Гран-при."""
    event = get_next_event()

    if not event:
        return "🏁 На данный момент ближайшая сессия не найдена."

    delta = event["datetime"] - get_now()

    return (
        f"⏱ <b>Ближайшая сессия</b>\n\n"
        f"{event['weekend_name']}\n"
        f"📌 Сессия: <b>{event['event_name']}</b>\n"
        f"🗓 {format_datetime(event['datetime'])}\n\n"
        f"До начала: <b>{format_timedelta(delta)}</b>"
    )


def get_weekend_text(weekend_id):
    weekend = WEEKENDS.get(weekend_id)

    if not weekend:
        return "Не удалось найти этот гоночный уик-энд."

    lines = [
        f"{weekend['name']}",
        "",
        "📅 <b>Расписание сессий:</b>",
        "",
    ]

    for event_name, dt in weekend["events"]:
        lines.append(
            f"• {event_name} — {format_datetime(make_aware(dt))}"
        )

    return "\n".join(lines)


def get_favorites_text(chat_id):
    user = get_user_data(chat_id)

    pilot = user["favorite_pilot"] or "не выбран"
    team = user["favorite_team"] or "не выбрана"

    return (
        "⭐ <b>Избранное</b>\n\n"
        f"🏎 Любимый пилот: <b>{pilot}</b>\n"
        f"🏁 Любимая команда: <b>{team}</b>\n\n"
        "Выбери, что хочешь изменить:"
    )


def get_subscription_text(chat_id):
    user = get_user_data(chat_id)

    if user["is_subscribed"]:
        status = "🟢 Подписка включена"
        description = (
            "Я буду отправлять напоминания о сессиях Формулы-1."
        )
    else:
        status = "🔴 Подписка выключена"
        description = (
            "Включи подписку, чтобы получать напоминания."
        )

    return (
        f"🔔 <b>Подписка</b>\n\n"
        f"{status}\n\n"
        f"{description}"
    )


# ============================================================
# БОТ
# ============================================================

if BOT_TOKEN == "PASTE_NEW_BOT_TOKEN_HERE":
    raise RuntimeError(
        "Не указан BOT_TOKEN. Вставь новый токен от BotFather "
        "или задай переменную окружения BOT_TOKEN."
    )

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

init_db()

# Режим ответа администратора пользователю:
# {admin_chat_id: target_user_chat_id}
reply_mode = {}

# Пользователи, которые сейчас готовят административную публикацию.
publish_state = {}

# Защита от повторной отправки одного и того же напоминания
sent_notifications = set()


# ============================================================
# /START
# ============================================================

@bot.message_handler(commands=["start"])
def handle_start(message):
    add_user(message.chat.id)

    bot.send_message(
        message.chat.id,
        get_start_text(),
        reply_markup=get_start_keyboard(),
    )


# ============================================================
# CALLBACK-КНОПКИ
# ============================================================

@bot.callback_query_handler(func=lambda call: True)
def handle_callback(call):
    chat_id = call.message.chat.id
    data = call.data

    try:
        bot.answer_callback_query(call.id)
    except Exception:
        pass

    # ========================================================
    # АДМИНИСТРАТИВНАЯ РАССЫЛКА
    # ========================================================

    if data == "broadcast_confirm":
        if chat_id != ADMIN_ID:
            return

        state = publish_state.get(chat_id)
        if not state or state.get("step") != "confirm":
            bot.answer_callback_query(
                call.id,
                "Черновик не найден или уже обработан.",
                show_alert=True,
            )
            return

        state["step"] = "sending"
        source_message_id = state["source_message_id"]

        bot.answer_callback_query(call.id, "Начинаю рассылку...")

        try:
            bot.edit_message_text(
                "⏳ Рассылка началась. Пожалуйста, не нажимай кнопку повторно.",
                chat_id,
                call.message.message_id,
            )
        except Exception:
            pass

        subscribers = get_subscribers()
        print(f"[BROADCAST] Получателей из базы: {len(subscribers)}")
        sent = 0
        failed = 0

        for recipient_id in subscribers:
            try:
                bot.copy_message(
                    chat_id=recipient_id,
                    from_chat_id=chat_id,
                    message_id=source_message_id,
                )
                sent += 1
            except Exception as error:
                failed += 1
                print(
                    f"[WARN] Не удалось отправить публикацию "
                    f"{recipient_id}: {error}"
                )

            time.sleep(0.08)

        publish_state.pop(chat_id, None)

        bot.send_message(
            chat_id,
            "🏁 <b>Рассылка завершена</b>\n\n"
            f"👥 Получателей: <b>{len(subscribers)}</b>\n"
            f"✅ Успешно отправлено: <b>{sent}</b>\n"
            f"⚠️ Не доставлено: <b>{failed}</b>",
        )
        return

    elif data == "broadcast_cancel":
        if chat_id != ADMIN_ID:
            return

        state = publish_state.pop(chat_id, None)

        if not state:
            bot.answer_callback_query(
                call.id,
                "Активной публикации нет.",
                show_alert=True,
            )
            return

        bot.answer_callback_query(call.id, "Публикация отменена.")

        try:
            bot.edit_message_text(
                "❌ Рассылка отменена. Подписчики ничего не получили.",
                chat_id,
                call.message.message_id,
            )
        except Exception:
            bot.send_message(
                chat_id,
                "❌ Рассылка отменена. Подписчики ничего не получили.",
            )
        return

    elif data == "back_main":
        bot.edit_message_text(
            "Главное меню 👇",
            chat_id,
            call.message.message_id,
        )
        bot.send_message(
            chat_id,
            "Выбери действие:",
            reply_markup=get_main_keyboard(chat_id),
        )

    elif data == "subscribe":
        set_subscription(chat_id, True)

        bot.edit_message_text(
            "🔔 <b>Подписка включена!</b>\n\n"
            "Теперь бот будет присылать напоминания о сессиях Формулы-1.",
            chat_id,
            call.message.message_id,
        )

    elif data == "unsubscribe":
        set_subscription(chat_id, False)

        bot.edit_message_text(
            "🔕 <b>Подписка отключена.</b>",
            chat_id,
            call.message.message_id,
        )

    elif data == "favorites":
        bot.edit_message_text(
            get_favorites_text(chat_id),
            chat_id,
            call.message.message_id,
            reply_markup=get_favorites_keyboard(),
        )

    elif data == "favorite_pilot":
        bot.edit_message_text(
            "🏎 <b>Выбери любимого пилота:</b>",
            chat_id,
            call.message.message_id,
            reply_markup=get_pilot_keyboard(),
        )

    elif data == "favorite_team":
        bot.edit_message_text(
            "🏁 <b>Выбери любимую команду:</b>",
            chat_id,
            call.message.message_id,
            reply_markup=get_team_keyboard(),
        )

    elif data.startswith("pilot_"):
        try:
            index = int(data.split("_", 1)[1])
            pilot = PILOTS[index]
        except (ValueError, IndexError):
            bot.answer_callback_query(
                call.id,
                "Не удалось выбрать пилота.",
                show_alert=True,
            )
            return

        set_pilot(chat_id, pilot)

        bot.edit_message_text(
            f"🏎 Любимый пилот сохранён:\n\n<b>{pilot}</b>",
            chat_id,
            call.message.message_id,
        )

    elif data.startswith("team_"):
        try:
            index = int(data.split("_", 1)[1])
            team = TEAMS[index]
        except (ValueError, IndexError):
            bot.answer_callback_query(
                call.id,
                "Не удалось выбрать команду.",
                show_alert=True,
            )
            return

        set_team(chat_id, team)

        bot.edit_message_text(
            f"🏁 Любимая команда сохранена:\n\n<b>{team}</b>",
            chat_id,
            call.message.message_id,
        )

    elif data.startswith("weekend_"):
        weekend_id = data.split("_", 1)[1]

        bot.edit_message_text(
            get_weekend_text(weekend_id),
            chat_id,
            call.message.message_id,
            reply_markup=types.InlineKeyboardMarkup().add(
                types.InlineKeyboardButton(
                    "⬅️ К списку сессий",
                    callback_data="racedate",
                )
            ),
        )

    elif data == "racedate":
        bot.edit_message_text(
            "📅 <b>Уик-энды Формулы-1</b>\n\n"
            "Выбери нужный уик-энд:",
            chat_id,
            call.message.message_id,
            reply_markup=get_weekend_keyboard(),
        )

    elif data == "feedback_cancel":
        bot.send_message(
            chat_id,
            "Обратная связь отменена.",
            reply_markup=get_main_keyboard(chat_id),
        )

    elif data.startswith("admin_reply_"):
        if chat_id != ADMIN_ID:
            return

        try:
            target_id = int(data.split("_", 2)[2])
        except ValueError:
            return

        reply_mode[chat_id] = target_id

        bot.send_message(
            ADMIN_ID,
            "Напиши сообщение для пользователя.\n"
            "Следующее отправленное тобой сообщение будет ему передано."
        )

    elif data.startswith("admin_ban_"):
        if chat_id != ADMIN_ID:
            return

        try:
            target_id = int(data.split("_", 2)[2])
        except ValueError:
            return

        # Пока не блокируем пользователя технически:
        # просто отключаем ему рассылку.
        set_subscription(target_id, False)

        bot.send_message(
            ADMIN_ID,
            f"🔕 Подписка пользователя {target_id} отключена."
        )


# ============================================================
# АДМИНСКАЯ КЛАВИАТУРА
# ============================================================

def get_feedback_admin_keyboard(user_id):
    keyboard = types.InlineKeyboardMarkup()

    keyboard.add(
        types.InlineKeyboardButton(
            "↩️ Ответить",
            callback_data=f"admin_reply_{user_id}",
        )
    )

    keyboard.add(
        types.InlineKeyboardButton(
            "🔕 Отключить рассылку",
            callback_data=f"admin_ban_{user_id}",
        )
    )

    return keyboard


# ============================================================
# ВСЕ ОСТАЛЬНЫЕ СООБЩЕНИЯ
# ============================================================

@bot.message_handler(commands=["publish"])
def handle_publish_command(message):
    """Начать создание публикации. Доступно только администратору."""
    if message.chat.id != ADMIN_ID:
        bot.send_message(
            message.chat.id,
            "⛔ Эта команда доступна только администратору.",
        )
        return

    publish_state[message.chat.id] = {"step": "waiting_text"}

    bot.send_message(
        message.chat.id,
        "📨 <b>Новая публикация</b>\n\n"
        "Отправь следующим сообщением готовый текст результатов.\n"
        "Можно использовать эмодзи и обычное Telegram-форматирование.\n\n"
        "Для отмены отправь /cancel.",
    )


@bot.message_handler(commands=["cancel"])
def handle_cancel_command(message):
    """Отменить текущую административную публикацию."""
    if message.chat.id != ADMIN_ID:
        return

    if publish_state.pop(message.chat.id, None):
        bot.send_message(message.chat.id, "❌ Публикация отменена.")
    else:
        bot.send_message(message.chat.id, "Сейчас нет активной публикации.")


@bot.message_handler(
    func=lambda message: (
        message.chat.id == ADMIN_ID
        and publish_state.get(message.chat.id, {}).get("step") == "waiting_text"
        and bool(message.text)
        and not message.text.startswith("/")
    )
)
def handle_publish_text(message):
    """Получить готовый текст и ждать подтверждения."""
    text = message.text.strip()

    if not text:
        bot.send_message(
            message.chat.id,
            "Текст пустой. Отправь публикацию ещё раз.",
        )
        return

    publish_state[message.chat.id] = {
        "step": "confirm",
        "source_message_id": message.message_id,
    }

    keyboard = types.InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        types.InlineKeyboardButton(
            "✅ Разослать всем",
            callback_data="broadcast_confirm",
        ),
        types.InlineKeyboardButton(
            "❌ Отменить",
            callback_data="broadcast_cancel",
        ),
    )

    subscriber_count = len(get_subscribers())
    bot.send_message(
        message.chat.id,
        "👀 <b>Предпросмотр публикации</b>\n\n"
        "Проверь сообщение ниже. Если всё правильно — нажми "
        "«Разослать всем».\n\n"
        f"📬 Сейчас в базе подписчиков: <b>{subscriber_count}</b>.",
    )

    bot.copy_message(
        chat_id=message.chat.id,
        from_chat_id=message.chat.id,
        message_id=message.message_id,
    )

    bot.send_message(
        message.chat.id,
        "Подтверждаешь рассылку?",
        reply_markup=keyboard,
    )


# ============================================================
# СТАТИСТИКА
# ============================================================

@bot.message_handler(commands=["stats"])
def handle_stats(message):
    if message.chat.id != ADMIN_ID:
        return

    users = get_all_users()
    subscribers = get_subscribers()

    bot.send_message(
        ADMIN_ID,
        "📊 <b>Статистика</b>\n\n"
        f"👤 Пользователей: <b>{len(users)}</b>\n"
        f"🔔 Подписчиков: <b>{len(subscribers)}</b>"
    )



@bot.message_handler(func=lambda message: True)
def handle_all_messages(message):
    chat_id = message.chat.id
    text = (message.text or "").strip()

    add_user(chat_id)

    # Ответ администратора пользователю
    if chat_id == ADMIN_ID and chat_id in reply_mode:
        target_user = reply_mode.pop(chat_id)

        try:
            bot.send_message(
                target_user,
                f"💬 <b>Ответ от администратора:</b>\n\n{text}",
            )
            bot.send_message(
                ADMIN_ID,
                "✅ Ответ отправлен пользователю.",
            )
        except Exception as error:
            bot.send_message(
                ADMIN_ID,
                f"❌ Не удалось отправить сообщение.\n{error}",
            )

        return

    # Команды, которых нет
    if text.startswith("/"):
        bot.send_message(
            chat_id,
            "Я не знаю такой команды.\n"
            "Используй кнопки ниже.",
            reply_markup=get_main_keyboard(chat_id),
        )
        return

    if text == "🚀 Поехали!":
        bot.send_message(
            chat_id,
            "Отлично! 🏁\nВыбирай действие:",
            reply_markup=get_main_keyboard(chat_id),
        )

    elif text == "⏱ Ближайшая сессия":
        bot.send_message(
            chat_id,
            get_race_text(),
            reply_markup=get_main_keyboard(chat_id),
        )

    elif text == "📅 Все сессии":
        bot.send_message(
            chat_id,
            "📅 <b>Уик-энды Формулы-1</b>\n\n"
            "Выбери нужный уик-энд:",
            reply_markup=get_weekend_keyboard(),
        )

    elif text == "🔔 Подписка":
        bot.send_message(
            chat_id,
            get_subscription_text(chat_id),
            reply_markup=get_subscription_keyboard(chat_id),
        )

    elif text == "⭐ Избранное":
        bot.send_message(
            chat_id,
            get_favorites_text(chat_id),
            reply_markup=get_favorites_keyboard(),
        )

    elif text == "💬 Обратная связь":
        bot.send_message(
            chat_id,
            "💬 Напиши сообщение, которое хочешь отправить "
            "администратору.\n\n"
            "Я передам его вместе с твоим Telegram ID.",
        )
        feedback_waiting.add(chat_id)

    else:
        if chat_id in feedback_waiting:
            feedback_waiting.discard(chat_id)

            user = message.from_user

            username = (
                f"@{user.username}"
                if user.username
                else "без username"
            )

            admin_text = (
                "💬 <b>Новое сообщение от пользователя</b>\n\n"
                f"👤 Имя: {user.first_name or 'не указано'}\n"
                f"🔹 Username: {username}\n"
                f"🆔 ID: <code>{chat_id}</code>\n\n"
                f"💭 Сообщение:\n{text}"
            )

            try:
                bot.send_message(
                    ADMIN_ID,
                    admin_text,
                    reply_markup=get_feedback_admin_keyboard(chat_id),
                )

                bot.send_message(
                    chat_id,
                    "✅ Сообщение отправлено администратору.",
                    reply_markup=get_main_keyboard(chat_id),
                )
            except Exception:
                bot.send_message(
                    chat_id,
                    "❌ Не удалось отправить сообщение. "
                    "Попробуй ещё раз позже.",
                    reply_markup=get_main_keyboard(chat_id),
                )
        else:
            bot.send_message(
                chat_id,
                "Используй кнопки меню 👇",
                reply_markup=get_main_keyboard(chat_id),
            )


# Пользователи, которые сейчас пишут обратную связь.
feedback_waiting = set()


# ============================================================
# РАССЫЛКА НАПОМИНАНИЙ
# ============================================================

REMINDER_MINUTES = {
    60: "через час",
    10: "через 10 минут",
    0: "прямо сейчас",
}


def notification_key(event, minutes_before):
    return (
        event["weekend_id"],
        event["event_name"],
        event["datetime"].isoformat(),
        minutes_before,
    )


def build_notification_text(event, minutes_before):
    if minutes_before == 60:
        title = "⏰ Сессия через час!"
    elif minutes_before == 10:
        title = "⚠️ Сессия через 10 минут!"
    else:
        title = "🏁 Сессия начинается сейчас!"

    return (
        f"{title}\n\n"
        f"{event['weekend_name']}\n"
        f"📌 <b>Сессия: {event['event_name']}</b>\n"
        f"🗓 {format_datetime(event['datetime'])}"
    )


def send_notification(event, minutes_before):
    key = notification_key(event, minutes_before)

    if key in sent_notifications:
        return

    sent_notifications.add(key)

    subscribers = get_subscribers()
    text = build_notification_text(event, minutes_before)

    for chat_id in subscribers:
        try:
            bot.send_message(chat_id, text)
        except Exception as error:
            print(
                f"[WARN] Не удалось отправить уведомление "
                f"{chat_id}: {error}"
            )


def notification_loop():
    """
    Проверяет календарь раз в 20 секунд.

    Важно: уведомление отправляется только один раз за текущий
    запуск процесса благодаря sent_notifications.
    """
    while True:
        try:
            now = get_now()

            for event in get_all_events():
                seconds_left = (
                    event["datetime"] - now
                ).total_seconds()

                for minutes_before in (60, 10, 0):
                    target = minutes_before * 60

                    # Допуск 20 секунд соответствует частоте проверки.
                    if target - 10 <= seconds_left <= target + 10:
                        send_notification(
                            event,
                            minutes_before,
                        )

        except Exception as error:
            print(f"[ERROR] Ошибка notification_loop: {error}")

        time.sleep(20)


# ============================================================
# ЗАПУСК
# ============================================================

if __name__ == "__main__":
    print("========================================")
    print(" F1 Reminder Bot")
    print(" Timezone: Europe/Moscow")
    print(" Bot is starting...")
    print("========================================")

    notification_thread = threading.Thread(
        target=notification_loop,
        daemon=True,
    )
    notification_thread.start()

    while True:
        try:
            bot.infinity_polling(
                skip_pending=True,
                timeout=30,
                long_polling_timeout=30,
            )
        except Exception as error:
            print(f"[ERROR] Ошибка polling: {error}")
            time.sleep(5)
