import telebot
import time
import threading
import sqlite3
import pytz
from datetime import datetime, timedelta
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton

# ==========================================
# НАСТРОЙКИ
# ==========================================
BOT_TOKEN = "9239411682:AAExitUjmybOwS70y0Cp_yX6fkJOow4_cz0"
ADMIN_ID = 7102362294 

MSK = pytz.timezone('Europe/Moscow')
def get_now(): return datetime.now(MSK)

# ==========================================
# СПИСКИ (ПИЛОТЫ И КОМАНДЫ)
# ==========================================
PILOTS = [
    "Макс Ферстаппен", "Исаак Хаджаp", "Ландо Норрис", "Оскар Пиастри",
    "Шарль Леклер", "Льюис Хэмилтон", "Джордж Расселл", "Кими Антонелли",
    "Фернандо Алонсо", "Лэнс Стролл", "Пьер Гасли", "Франко Колапинто",
    "Александр Албон", "Карлос Сайнс", "Лайам Лоусон", "Арвид Линдблад",
    "Эстебан Окон", "Оливер Берман", "Нико Хюлькенберг", "Габриэль Бортолето",
    "Серхио Перес", "Валттери Боттас"
]

TEAMS = [
    "Red Bull Racing", "McLaren", "Ferrari", "Mercedes", 
    "Aston Martin", "Alpine", "Williams", "Racing Bulls", 
    "Haas", "Audi", "Cadillac"
]

# ==========================================
# РЕЗУЛЬТАТЫ (ПРАКТИКА 2)
# ==========================================
# Формат: { "Пилот": позиция, "Команда": очки }
FP2_RESULTS = {
    "Кими Антонелли": 1,
    "Джордж Расселл": 2,
    "Ландо Норрис": 3,
    "Оскар Пиастри": 4,
    "Макс Ферстаппен": 5,
    "Исаак Хаджаp": 6,
    "Шарль Леклер": 7,
    "Льюис Хэмилтон": 8,
    "Лайам Лоусон": 9,
    "Арвид Линдблад": 10,
    "Габриэль Бортолето": 11,
    "Пьер Гасли": 12,
    "Нико Хюлькенберг": 13,
    "Александр Албон": 14,
    "Франко Колапинто": 15,
    "Карлос Сайнс": 16,
    "Рафаэль Камара": 17,
    "Оливер Берман": 18,
    "Фернандо Алонсо": 19,
    "Лэнс Стролл": 20,
    "Валттери Боттас": 21,
    "Серхио Перес": 22
}

TEAM_RESULTS = {
    "Mercedes": "Лучшее время (1-2 места)",
    "McLaren": "3-4 места",
    "Red Bull Racing": "5-6 места",
    "Ferrari": "7-8 места",
    "Racing Bulls": "9-10 места",
    "Audi": "11, 13 места",
    "Alpine": "12, 15 места",
    "Williams": "14, 16 места",
    "Haas": "17, 18 места",
    "Aston Martin": "19, 20 места",
    "Cadillac": "21, 22 места"
}

# ==========================================
# БАЗА ДАННЫХ
# ==========================================
def init_db():
    try:
        conn = sqlite3.connect('bot.db')
        cursor = conn.cursor()
        cursor.execute('''CREATE TABLE IF NOT EXISTS users 
                          (chat_id INTEGER PRIMARY KEY, is_subscribed INTEGER,
                           favorite_pilot TEXT, favorite_team TEXT)''')
        try: cursor.execute("ALTER TABLE users ADD COLUMN favorite_pilot TEXT")
        except: pass
        try: cursor.execute("ALTER TABLE users ADD COLUMN favorite_team TEXT")
        except: pass
        conn.commit()
        conn.close()
    except Exception as e: print(f"DB Init Error: {e}")

def add_user(chat_id):
    try:
        conn = sqlite3.connect('bot.db')
        cursor = conn.cursor()
        cursor.execute("INSERT OR IGNORE INTO users (chat_id, is_subscribed) VALUES (?, 0)", (chat_id,))
        conn.commit()
        conn.close()
    except Exception as e: print(f"DB Add Error: {e}")

def set_pilot(chat_id, pilot):
    try:
        conn = sqlite3.connect('bot.db')
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET favorite_pilot = ? WHERE chat_id = ?", (pilot, chat_id))
        conn.commit()
        conn.close()
    except Exception as e: print(f"Set Pilot Error: {e}")

def set_team(chat_id, team):
    try:
        conn = sqlite3.connect('bot.db')
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET favorite_team = ? WHERE chat_id = ?", (team, chat_id))
        conn.commit()
        conn.close()
    except Exception as e: print(f"Set Team Error: {e}")

def get_user_data(chat_id):
    try:
        conn = sqlite3.connect('bot.db')
        cursor = conn.cursor()
        cursor.execute("SELECT favorite_pilot, favorite_team FROM users WHERE chat_id = ?", (chat_id,))
        res = cursor.fetchone()
        conn.close()
        return res if res else (None, None)
    except: return (None, None)

def get_all_users():
    try:
        conn = sqlite3.connect('bot.db')
        cursor = conn.cursor()
        cursor.execute("SELECT chat_id FROM users")
        users = [row[0] for row in cursor.fetchall()]
        conn.close()
        return users
    except: return []

def get_subscribers():
    try:
        conn = sqlite3.connect('bot.db')
        cursor = conn.cursor()
        cursor.execute("SELECT chat_id FROM users WHERE is_subscribed = 1")
        subs = [row[0] for row in cursor.fetchall()]
        conn.close()
        return subs
    except: return []

# ==========================================
# РАСПИСАНИЕ
# ==========================================
WEEKENDS = {
    "🇶🇦 Гран-при Катара (27-29 ноя)": [
        (MSK.localize(datetime(2026, 11, 27, 16, 30)), "Практика 1"),
        (MSK.localize(datetime(2026, 11, 27, 20, 0)), "Практика 2"),
        (MSK.localize(datetime(2026, 11, 28, 17, 30)), "Практика 3"),
        (MSK.localize(datetime(2026, 11, 28, 21, 0)), "Квалификация"),
        (MSK.localize(datetime(2026, 11, 29, 19, 0)), "🏁 ГОНКА")
    ],
    "🇦🇪 Гран-при Абу-Даби (4-6 дек)": [
        (MSK.localize(datetime(2026, 12, 4, 12, 30)), "Практика 1"),
        (MSK.localize(datetime(2026, 12, 4, 16, 0)), "Практика 2"),
        (MSK.localize(datetime(2026, 12, 5, 13, 30)), "Практика 3"),
        (MSK.localize(datetime(2026, 12, 5, 17, 0)), "Квалификация"),
        (MSK.localize(datetime(2026, 12, 6, 16, 0)), "🏁 ГОНКА")
    ]
}
# ==========================================
# БИБЛИОТЕКА РЕЗУЛЬТАТОВ (АРХИВ)
# ==========================================
HISTORY = {
    "🇶🇦 Гран-при Катара (27-29 ноя)": {
        "Практика 1": {
            "Кими Антонелли": 1, "Джордж Расселл": 2, "Исаак Хаджаp": 3,
            "Ландо Норрис": 4, "Оскар Пиастри": 5, "Макс Ферстаппен": 6,
            "Шарль Леклер": 7, "Льюис Хэмилтон": 8, "Арвид Линдблад": 9,
            "Пьер Гасли": 10, "Габриэль Бортолето": 11, "Франко Колапинто": 12,
            "Нико Хюлькенберг": 13, "Лайам Лоусон": 14, "Рафаэль Камара": 15,
            "Александр Албон": 16, "Оливер Берман": 17, "Карлос Сайнс": 18,
            "Д. Кроуфорд": 19, "Лэнс Стролл": 20, "Серхио Перес": 21, "Валттери Боттас": 22
        },
        "Практика 2": {
            "Кими Антонелли": 1, "Джордж Расселл": 2, "Ландо Норрис": 3,
            "Оскар Пиастри": 4, "Макс Ферстаппен": 5, "Исаак Хаджаp": 6,
            "Шарль Леклер": 7, "Льюис Хэмилтон": 8, "Лайам Лоусон": 9,
            "Арвид Линдблад": 10, "Габриэль Бортолето": 11, "Пьер Гасли": 12,
            "Нико Хюлькенберг": 13, "Александр Албон": 14, "Франко Колапинто": 15,
            "Карлос Сайнс": 16, "Рафаэль Камара": 17, "Оливер Берман": 18,
            "Фернандо Алонсо": 19, "Лэнс Стролл": 20, "Валттери Боттас": 21, "Серхио Перес": 22
        },
        "Практика 3": {
            "Кими Антонелли": 1, "Джордж Расселл": 2, "Макс Ферстаппен": 3,
            "Исаак Хаджаp": 4, "Шарль Леклер": 5, "Ландо Норрис": 6,
            "Оскар Пиастри": 7, "Арвид Линдблад": 8, "Льюис Хэмилтон": 9,
            "Лайам Лоусон": 10, "Нико Хюлькенберг": 11, "Габриэль Бортолето": 12,
            "Оливер Берман": 13, "Пьер Гасли": 14, "Рафаэль Камара": 15,
            "Франко Колапинто": 16, "Фернандо Алонсо": 17, "Карлос Сайнс": 18,
            "Александр Албон": 19, "Лэнс Стролл": 20, "Валттери Боттас": 21, "Серхио Перес": 22
        }
    }
}
# ==========================================
# КЛАВИАТУРЫ
# ==========================================
def get_start_keyboard():
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("🚀 Поехали!", callback_data="go"))
    return markup

def get_main_keyboard(chat_id):
    try:
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("🏁 Ближайшая гонка", callback_data="next"))
        markup.add(InlineKeyboardButton("📅 Все гонки", callback_data="racedate"))
        
        conn = sqlite3.connect('bot.db')
        cursor = conn.cursor()
        cursor.execute("SELECT is_subscribed FROM users WHERE chat_id = ?", (chat_id,))
        res = cursor.fetchone()
        conn.close()
        is_sub = res[0] if res else 0
        
        if is_sub == 1:
            pilot, team = get_user_data(chat_id)
            p_text = f"👤 {pilot}" if pilot else "👤 Мой пилот"
            t_text = f"🏎️ {team}" if team else "🏎️ Моя команда"
            markup.add(InlineKeyboardButton(p_text, callback_data="choose_pilot"))
            markup.add(InlineKeyboardButton(t_text, callback_data="choose_team"))
            
            markup.add(InlineKeyboardButton("📩 Сообщить о проблеме", callback_data="feedback"))
            markup.add(InlineKeyboardButton("🔕 Отписаться", callback_data="unsubscribe"))
        else:
            markup.add(InlineKeyboardButton("🔔 Подписаться", callback_data="subscribe"))
            
        return markup
    except: return InlineKeyboardMarkup()

def get_weekend_keyboard():
    markup = InlineKeyboardMarkup()
    for i, name in enumerate(WEEKENDS.keys(), 1):
        markup.add(InlineKeyboardButton(name, callback_data=f"weekend_{i}"))
    # Добавляем кнопку для архива результатов
    markup.add(InlineKeyboardButton("🏆 Результаты", callback_data="archive_menu"))
    markup.add(InlineKeyboardButton("⬅️ Назад", callback_data="back"))
    return markup

def get_pilots_keyboard():
    markup = InlineKeyboardMarkup()
    for i in range(0, len(PILOTS), 2):
        row = []
        row.append(InlineKeyboardButton(PILOTS[i], callback_data=f"pilot_{i}"))
        if i + 1 < len(PILOTS):
            row.append(InlineKeyboardButton(PILOTS[i+1], callback_data=f"pilot_{i+1}"))
        markup.add(*row)
    markup.add(InlineKeyboardButton("⬅️ Назад", callback_data="back"))
    return markup

def get_teams_keyboard():
    markup = InlineKeyboardMarkup()
    for i, team in enumerate(TEAMS):
        markup.add(InlineKeyboardButton(team, callback_data=f"team_{i}"))
    markup.add(InlineKeyboardButton("⬅️ Назад", callback_data="back"))
    return markup

def get_feedback_admin_keyboard(user_id):
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("🚫 Забанить", callback_data=f"ban_{user_id}"))
    markup.add(InlineKeyboardButton("💬 Ответить", callback_data=f"reply_{user_id}"))
    return markup

# ==========================================
# ИНИЦИАЛИЗАЦИЯ
# ==========================================
try:
    bot = telebot.TeleBot(BOT_TOKEN)
    init_db()
    print("Бот запущен и ждет сообщений...")
except Exception as e: print(f"Ошибка при запуске: {e}")

reply_mode = {}

# ==========================================
# РАССЫЛКА РЕЗУЛЬТАТОВ (Вызовется один раз при запуске)
# ==========================================
def send_results():
    print("Начинаю рассылку результатов...")
    subs = get_subscribers()
    
    # 1. Общая рассылка
    general_text = "🏁 **Результаты Практики 2 (Катар):**\n\n"
    for pilot, place in sorted(FP2_RESULTS.items(), key=lambda x: x[1]):
        general_text += f"{place}. {pilot}\n"
    
    for user in subs:
        try: 
            bot.send_message(user, general_text, parse_mode='Markdown')
            time.sleep(0.1)
        except: pass

    # 2. Персональная рассылка (только тем, у кого выбран пилот/команда)
    for user in subs:
        pilot, team = get_user_data(user)
        if pilot or team:
            personal_text = "🏎️ **Твой персональный результат:**\n\n"
            if pilot and pilot in FP2_RESULTS:
                place = FP2_RESULTS[pilot]
                personal_text += f"👤 Твой любимый пилот *{pilot}* показал {place}-е время.\n"
            if team and team in TEAM_RESULTS:
                team_info = TEAM_RESULTS[team]
                personal_text += f"🏎️ Твоя любимая команда *{team}*: {team_info}.\n"
            
            try:
                bot.send_message(user, personal_text, parse_mode='Markdown')
                time.sleep(0.1)
            except: pass
    
    print("Рассылка завершена!")

# Запускаем рассылку в отдельном потоке, чтобы не блокировать бота
threading.Thread(target=send_results, daemon=True).start()


# ==========================================
# ОБРАБОТЧИКИ
# ==========================================
@bot.message_handler(commands=['start'])
def start_message(message):
    try:
        add_user(message.chat.id)
        bot.send_message(message.chat.id, 
            "Привет! Я бот-напоминалка Ф1. 🏎️\n\n"
            "Все времена указаны по МСК.\nНажми на кнопку ниже, чтобы начать!",
            reply_markup=get_start_keyboard())
    except Exception as e: print(f"Start Error: {e}")

@bot.callback_query_handler(func=lambda call: True)
def handle_callback(call):
    try:
        chat_id = call.message.chat.id
        bot.answer_callback_query(call.id)
        
        if call.data == "go":
            bot.edit_message_text("Отлично! Выбери действие:", chat_id, call.message.message_id, reply_markup=get_main_keyboard(chat_id))
        
        elif call.data == "next":
            all_events = []
            for weekend in WEEKENDS.values():
                all_events.extend(weekend)
            now = get_now()
            upcoming = [e for e in all_events if e[0] > now]
            if not upcoming:
                text = "Пока нет будущих событий."
            else:
                upcoming.sort(key=lambda x: x[0])
                next_date, next_name = upcoming[0]
                delta = next_date - now
                days, hours, minutes = delta.days, delta.seconds // 3600, (delta.seconds % 3600) // 60
                text = f"🏁 Ближайшее событие: *{next_name}*\n📅 Старт: {next_date.strftime('%d.%m в %H:%M')} (МСК)\n⏳ Осталось: {days} д. {hours} ч. {minutes} мин."
            bot.send_message(chat_id, text, parse_mode='Markdown', reply_markup=get_main_keyboard(chat_id))

        elif call.data == "racedate":
            bot.send_message(chat_id, "📅 Выбери уикенд:", reply_markup=get_weekend_keyboard())

        elif call.data.startswith("weekend_"):
            index = int(call.data.split("_")[1]) - 1
            weekend_name = list(WEEKENDS.keys())[index]
            text = f"📅 *Расписание: {weekend_name}* (МСК)\n\n"
            for race_time, race_name in WEEKENDS[weekend_name]:
                text += f"• {race_time.strftime('%d.%m в %H:%M')} — {race_name}\n"
            bot.send_message(chat_id, text, parse_mode='Markdown', reply_markup=get_main_keyboard(chat_id))

        # --- АРХИВ РЕЗУЛЬТАТОВ ---
elif call.data == "archive_menu":
    markup = InlineKeyboardMarkup()
    # Показываем список сессий, по которым есть результаты
    weekend_name = list(HISTORY.keys())[0] # Берем первый уикенд (Катар)
    for session_name in HISTORY[weekend_name].keys():
        markup.add(InlineKeyboardButton(session_name, callback_data=f"res_{session_name}"))
    markup.add(InlineKeyboardButton("⬅️ Назад", callback_data="back"))
    bot.edit_message_text("🏆 Выбери сессию для просмотра результатов:", chat_id, call.message.message_id, reply_markup=markup)

elif call.data.startswith("res_"):
    session_name = call.data.split("res_")[1]
    weekend_name = list(HISTORY.keys())[0]
    results = HISTORY[weekend_name].get(session_name, {})
    
    if not results:
        bot.send_message(chat_id, "Пока нет результатов для этой сессии.")
    else:
        text = f"🏆 *Результаты: {session_name}* (МСК)\n\n"
        for pilot, place in sorted(results.items(), key=lambda x: x[1]):
            text += f"{place}. {pilot}\n"
        bot.send_message(chat_id, text, parse_mode='Markdown', reply_markup=get_main_keyboard(chat_id))

        elif call.data == "choose_pilot":
            bot.send_message(chat_id, "👤 Выбери своего любимого пилота:", reply_markup=get_pilots_keyboard())

        elif call.data.startswith("pilot_"):
            index = int(call.data.split("_")[1])
            pilot = PILOTS[index]
            set_pilot(chat_id, pilot)
            bot.send_message(chat_id, f"✅ Твой любимый пилот: *{pilot}*. Теперь я буду учитывать это в уведомлениях!", parse_mode='Markdown', reply_markup=get_main_keyboard(chat_id))

        elif call.data == "choose_team":
            bot.send_message(chat_id, "🏎️ Выбери свою любимую команду:", reply_markup=get_teams_keyboard())

        elif call.data.startswith("team_"):
            index = int(call.data.split("_")[1])
            team = TEAMS[index]
            set_team(chat_id, team)
            bot.send_message(chat_id, f"✅ Твоя любимая команда: *{team}*. Буду болеть за них вместе с тобой!", parse_mode='Markdown', reply_markup=get_main_keyboard(chat_id))

        elif call.data == "subscribe":
            conn = sqlite3.connect('bot.db')
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET is_subscribed = 1 WHERE chat_id = ?", (chat_id,))
            conn.commit()
            conn.close()
            bot.send_message(chat_id, "✅ Поздравляю, ты подписан! Я пришлю напоминания за час, за 10 минут и в момент старта.\n\n"
                                      "💡 Теперь ты можешь выбрать любимого пилота и команду!", 
                             reply_markup=get_main_keyboard(chat_id))

        elif call.data == "unsubscribe":
            conn = sqlite3.connect('bot.db')
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET is_subscribed = 0, favorite_pilot = NULL, favorite_team = NULL WHERE chat_id = ?", (chat_id,))
            conn.commit()
            conn.close()
            bot.send_message(chat_id, "❌ Ты отписан. Все данные о любимом пилоте и команде удалены.", 
                             reply_markup=get_main_keyboard(chat_id))

        elif call.data == "feedback":
            bot.send_message(chat_id, "📝 Напиши свою жалобу или идею.")

        elif call.data == "back":
            bot.edit_message_text("Главное меню:", chat_id, call.message.message_id, reply_markup=get_main_keyboard(chat_id))

        elif call.data.startswith("ban_"):
            user_id = int(call.data.split("_")[1])
            bot.send_message(user_id, "🚫 Твоя жалоба отклонена. Выдан мут на 24 часа за нарушение правил.")
            bot.edit_message_text("🚫 Пользователь забанен на 24 часа.", chat_id, call.message.message_id)

        elif call.data.startswith("reply_"):
            user_id = int(call.data.split("_")[1])
            reply_mode[chat_id] = user_id
            bot.send_message(chat_id, "💬 Напиши текст ответа для пользователя:")

    except Exception as e:
        print(f"Callback Error: {e}")
        try: bot.send_message(call.message.chat.id, "Произошла небольшая ошибка. Попробуй еще раз.", reply_markup=get_main_keyboard(call.message.chat.id))
        except: pass

@bot.message_handler(commands=['stats'])
def stats(message):
    try:
        if message.chat.id != ADMIN_ID:
            bot.send_message(message.chat.id, "У тебя нет прав на эту команду.")
            return
        all_u = get_all_users()
        subs = get_subscribers()
        bot.send_message(ADMIN_ID, f"📊 Всего пользователей: {len(all_u)}\n🔔 Подписчиков: {len(subs)}")
    except Exception as e: print(f"Stats Error: {e}")

@bot.message_handler(func=lambda message: True)
def handle_all_messages(message):
    try:
        if message.chat.id == ADMIN_ID and message.chat.id in reply_mode:
            user_id = reply_mode[message.chat.id]
            bot.send_message(user_id, f"💬 *Ответ разработчика:*\n\n{message.text}", parse_mode='Markdown')
            bot.send_message(ADMIN_ID, "✅ Ответ отправлен пользователю.")
            del reply_mode[message.chat.id]
            return

        if message.text.startswith('/'):
            bot.send_message(message.chat.id, "Я не знаю такой команды. Используй кнопки ниже.", reply_markup=get_main_keyboard(message.chat.id))
        else:
            bot.send_message(ADMIN_ID, 
                             f"📩 Жалоба от {message.from_user.username} (ID: {message.chat.id}):\n\n{message.text}",
                             reply_markup=get_feedback_admin_keyboard(message.chat.id))
            bot.send_message(message.chat.id, "✅ Спасибо! Твоя жалоба передана разработчику.", reply_markup=get_main_keyboard(message.chat.id))
    except Exception as e: print(f"Message Error: {e}")

# ==========================================
# НАПОМИНАНИЯ
# ==========================================
def reminder_worker():
    sent_reminders = set()
    while True:
        try:
            now = get_now()
            subs = get_subscribers()
            for weekend_name, events in WEEKENDS.items():
                for event_time, event_name in events:
                    delta = event_time - now
                    minutes_left = delta.total_seconds() / 60
                    if subs:
                        if 59.5 < minutes_left <= 60.5 and f"{event_name}_1h" not in sent_reminders:
                            for user in subs:
                                try: bot.send_message(user, f"⏰ *Напоминание за час!*\nДо старта '{event_name}' остался 1 час (МСК).")
                                except: pass
                            sent_reminders.add(f"{event_name}_1h")
                        elif 9.5 < minutes_left <= 10.5 and f"{event_name}_10m" not in sent_reminders:
                            for user in subs:
                                try: bot.send_message(user, f"🔔 *Напоминание за 10 минут!*\nДо старта '{event_name}' осталось 10 минут. Готовь чипсы! 🍿")
                                except: pass
                            sent_reminders.add(f"{event_name}_10m")
                        elif -0.5 < minutes_left <= 0.5 and f"{event_name}_start" not in sent_reminders:
                            for user in subs:
                                try: bot.send_message(user, f"🏁 *СЕССИЯ НАЧАЛАСЬ!*\n'{event_name}' уже в эфире! 🏎️💨")
                                except: pass
                            sent_reminders.add(f"{event_name}_start")
            time.sleep(30)
        except Exception as e:
            print(f"Reminder Error: {e}")
            time.sleep(30)

threading.Thread(target=reminder_worker, daemon=True).start()

if __name__ == "__main__":
    try:
        bot.polling(none_stop=True)
    except Exception as e: print(f"Polling Error: {e}")
