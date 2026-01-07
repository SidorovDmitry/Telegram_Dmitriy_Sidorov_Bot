"""
Telegram-бот с поддержкой администраторов, хранением пользователей и статистикой.

Этот модуль реализует Telegram-бота, который:
- Позволяет разграничивать доступ между администраторами и обычными пользователями.
- Автоматически сохраняет данные о пользователях в JSON-файл при первом запуске.
- Предоставляет команды для просмотра статистики.
- Использует переменные окружения для безопасного хранения конфигурации.

Требует установленные переменные окружения:
- TELEGRAM_TOKEN: токен бота от @BotFather.
- ADMIN_IDS: строка с ID администраторов, разделённых запятыми.
"""

import telebot
import os
import logging
import json
from datetime import datetime
from dotenv import load_dotenv
from telebot import types

# Загрузка переменных окружения
load_dotenv(encoding='utf-8')

# Настройка логирования
logging.basicConfig(level=logging.INFO)

# Проверка наличия токена
TOKEN = os.getenv('TELEGRAM_TOKEN')
if not TOKEN:
    logging.error("Токен не найден! Убедитесь, что установлено TELEGRAM_TOKEN в переменных окружения.")
    exit(1)

bot = telebot.TeleBot(TOKEN)

# Получение и преобразование списка администраторов
ADMIN_IDS_RAW = os.getenv('ADMIN_IDS', '')
ADMIN_IDS = set()
if ADMIN_IDS_RAW.strip():
    for id_str in ADMIN_IDS_RAW.split(','):
        id_str = id_str.strip()
        if id_str.isdigit():
            ADMIN_IDS.add(int(id_str))
        else:
            logging.warning(f"Пропущено недопустимое значение ID администратора: '{id_str}'")
else:
    logging.warning("Переменная ADMIN_IDS пуста. Нет администраторов.")

# Файл для хранения пользователей
USERS_FILE = 'users.json'


def load_users():
    """
    Загружает список известных пользователей из JSON-файла.

    Читает файл `users.json` и возвращает множество ID пользователей.
    Если файл не существует или повреждён, возвращается пустое множество.

    Returns:
        set: Множество целочисленных ID пользователей.
    """
    if os.path.exists(USERS_FILE):
        try:
            with open(USERS_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                # Возвращаем только ключи (user_id) как множество
                return set(int(uid) for uid in data.keys())
        except (json.JSONDecodeError, ValueError) as e:
            logging.error(f"Ошибка при чтении файла пользователей: {e}")
            return set()
    else:
        logging.info("Файл пользователей не найден. Создаётся новый.")
        return set()


def save_user(user_id, first_name, last_name, username):
    """
    Сохраняет данные пользователя в JSON-файл.

    Если пользователь с таким ID ещё не существует, добавляет его в файл
    вместе с именем, фамилией, никнеймом и временем первого входа.

    Args:
        user_id (int): Уникальный идентификатор пользователя в Telegram.
        first_name (str): Имя пользователя.
        last_name (str): Фамилия пользователя (может быть пустой строкой).
        username (str): Никнейм пользователя (может быть "нет").
    """
    users = {}
    if os.path.exists(USERS_FILE):
        try:
            with open(USERS_FILE, 'r', encoding='utf-8') as f:
                users = json.load(f)
        except (json.JSONDecodeError, ValueError):
            logging.warning("Файл users.json повреждён. Создаётся новый.")

    user_id_str = str(user_id)
    if user_id_str not in users:
        users[user_id_str] = {
            'first_name': first_name,
            'last_name': last_name,
            'username': username,
            'joined_at': datetime.now().isoformat()
        }
        try:
            with open(USERS_FILE, 'w', encoding='utf-8') as f:
                json.dump(users, f, ensure_ascii=False, indent=2)
            logging.info(f"Пользователь сохранён: {user_id} ({first_name})")
        except Exception as e:
            logging.error(f"Ошибка при сохранении пользователя {user_id}: {e}")


def get_total_users():
    """
    Возвращает общее количество пользователей, сохранённых в базе.

    Читает файл `users.json` и подсчитывает количество записей.
    При ошибке чтения возвращается 0.

    Returns:
        int: Количество пользователей или 0 в случае ошибки.
    """
    if not os.path.exists(USERS_FILE):
        return 0
    try:
        with open(USERS_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return len(data)
    except Exception as e:
        logging.error(f"Ошибка при подсчёте пользователей: {e}")
        return 0


# Загружаем пользователей при старте
KNOWN_USERS = load_users()
logging.info(f"Загружено {len(KNOWN_USERS)} пользователей из базы.")


def is_admin(user_id):
    """
    Проверяет, является ли пользователь администратором.

    Args:
        user_id (int): ID пользователя в Telegram.

    Returns:
        bool: True, если пользователь есть в списке администраторов, иначе False.
    """
    return user_id in ADMIN_IDS


def send_html_message(chat_id, text):
    """
    Отправляет сообщение с HTML-разметкой в указанный чат.

    При ошибке отправки (например, пользователь заблокировал бота)
    ошибка записывается в лог, но бот продолжает работу.

    Args:
        chat_id (int): Идентификатор чата или пользователя.
        text (str): Текст сообщения с поддержкой HTML-тегов.
    """
    try:
        bot.send_message(chat_id, text, parse_mode='HTML')
    except Exception as e:
        logging.error(f"Ошибка при отправке сообщения в чат {chat_id}: {e}")


@bot.message_handler(commands=['start', 'hello'])
def start(message):
    """
    Обработчик команд /start и /hello.

    Приветствует пользователя, определяет его статус (админ/пользователь)
    и сохраняет в базу при первом запуске.

    Args:
        message (telebot.types.Message): Объект входящего сообщения.
    """
    user_id = message.from_user.id
    first_name = message.from_user.first_name or "Пользователь"
    last_name = message.from_user.last_name or ""
    username = message.from_user.username or "нет"

    # Сохраняем пользователя, если его ещё нет
    if user_id not in KNOWN_USERS:
        save_user(user_id, first_name, last_name, username)
        KNOWN_USERS.add(user_id)

    full_name = f"{first_name} {last_name}".strip()
    status = "👑 <b>Администратор</b>" if is_admin(user_id) else "👤 Пользователь"

    help_link = "/help"
    text = (
        f'Привет, {full_name}! 🌟\n'
        f'Вы вошли как: {status}\n\n'
        'Я — простой Telegram-бот.\n'
        f'Напиши {help_link}, чтобы узнать, что я умею.'
    )
    send_html_message(message.chat.id, text)


@bot.message_handler(commands=['site', 'website'])
def site(message):
    """
    Обработчик команд /site и /website.

    Отправляет пользователю ссылку на Google.

    Args:
        message (telebot.types.Message): Объект входящего сообщения.
    """
    send_html_message(message.chat.id, '🌐 Вот сайт: https://www.google.com/')


@bot.message_handler(commands=['help'])
def help_command(message):
    """
    Обработчик команды /help.

    Отправляет пользователю справочное сообщение с доступными командами.
    Для администраторов включает дополнительные команды.

    Args:
        message (telebot.types.Message): Объект входящего сообщения.
    """
    is_user_admin = is_admin(message.from_user.id)
    if is_user_admin:
        help_text = (
            "<b>👑 Админ-меню:</b>\n"
            "/start — начать\n"
            "/hello — поздороваться\n"
            "/help — это меню\n"
            "/site — открыть Google\n"
            "/admin — админ-панель\n"
            "/stats — статистика бота\n\n"
            "<i>Также понимаю:</i>\n• привет • пока • id"
        )
    else:
        help_text = (
            "<b>Доступные команды:</b>\n"
            "/start — начать диалог\n"
            "/hello — поздороваться\n"
            "/help — показать это меню\n"
            "/site — получить ссылку на Google\n"
            "/stats — моя статистика\n\n"
            "<i>Также я понимаю:</i>\n• привет • пока • id"
        )

    send_html_message(message.chat.id, help_text)


@bot.message_handler(commands=['stats'])
def stats(message):
    """
    Обработчик команды /stats.

    Отправляет статистику использования бота.
    Администраторы видят общее количество пользователей и число администраторов.
    Обычные пользователи — свой ID и общее количество пользователей.

    Args:
        message (telebot.types.Message): Объект входящего сообщения.
    """
    user_id = message.from_user.id
    total_users = get_total_users()

    if is_admin(user_id):
        bot_stats = (
            "📊 <b>Статистика бота</b>\n"
            f"• Всего пользователей: <code>{total_users}</code>\n"
            f"• Администраторов: <code>{len(ADMIN_IDS)}</code>\n"
            f"• Вы — администратор"
        )
    else:
        bot_stats = (
            "📊 <b>Ваша статистика</b>\n"
            f"• Ваш ID: <code>{user_id}</code>\n"
            f"• Всего пользователей в боте: <code>{total_users}</code>"
        )

    send_html_message(message.chat.id, bot_stats)


@bot.message_handler(commands=['admin'])
def admin_panel(message):
    """
    Обработчик команды /admin.

    Предоставляет доступ к админ-панели только авторизованным администраторам.

    Args:
        message (telebot.types.Message): Объект входящего сообщения.
    """
    if is_admin(message.from_user.id):
        text = (
            "🔐 Добро пожаловать в админ-панель, <b>{name}</b>! 🛠️\n"
            "Здесь могут быть: статистика, рассылки, управление и т.д."
        ).format(name=message.from_user.first_name)
        send_html_message(message.chat.id, text)
    else:
        send_html_message(
            message.chat.id,
            "⛔ У вас нет доступа к этой команде.\n"
            "Вы не являетесь администратором."
        )


@bot.message_handler(content_types=['text'])
def info(message):
    """
    Универсальный обработчик текстовых сообщений.

    Реагирует на ключевые слова: "привет", "пока", "id".
    Для всех остальных сообщений возвращает подсказку.

    Args:
        message (telebot.types.Message): Объект входящего сообщения.
    """
    text = message.text.lower().strip()
    first_name = message.from_user.first_name or "Пользователь"
    last_name = message.from_user.last_name or ""
    full_name = f"{first_name} {last_name}".strip()

    try:
        if text == 'привет':
            send_html_message(message.chat.id, f'Привет, {full_name}! 😊')
        elif text == 'пока':
            send_html_message(message.chat.id, f'Пока, {full_name}! 👋')
        elif text == 'id':
            user_id = message.from_user.id
            if is_admin(user_id):
                response = (
                    f"Ваш ID: <code>{user_id}</code> ✅\n"
                    "<i>Вы — администратор бота.</i>"
                )
            else:
                response = f"Ваш ID: <code>{user_id}</code>"
            send_html_message(message.chat.id, response)
        else:
            send_html_message(
                message.chat.id,
                f'Я не понял команду: <i>"{message.text}"</i>.\n'
                'Напиши /help, чтобы увидеть список доступных команд.'
            )
    except Exception as e:
        logging.error(f"Ошибка при обработке сообщения от {message.from_user.id}: {e}")
        send_html_message(message.chat.id, "Произошла ошибка. Попробуй позже.")

@bot.message_handler(content_types=['photo'])
def handle_photo(message):
    markup = types.InlineKeyboardMarkup()
    btn1 = types.InlineKeyboardButton('Перейти на сайт', url='https://www.google.com/')
    markup.row(btn1)
    btn2 = types.InlineKeyboardButton('Удалить фото', callback_data='delete_photo')
    btn3 = types.InlineKeyboardButton('Изменить текст', callback_data='edit_text')
    markup.row(btn2, btn3)
    bot.reply_to(message, "📸 Принял фото!", reply_markup=markup)


@bot.callback_query_handler(func=lambda call: True)
def callback_message(call):
    if call.data == 'delete_photo':
        bot.delete_message(call.message.chat.id, call.message.message_id - 1)
    elif call.data == 'edit_text':
        bot.edit_message_text("📝 Изменен текст!", call.message.chat.id, call.message.message_id, )


@bot.message_handler(content_types=['audio'])
def handle_audio(message):    bot.reply_to(message, "🎵 Принял аудио!")


# Запуск бота
if __name__ == "__main__":
    """
    Точка входа в приложение.

    Логирует запуск бота и начинает режим опроса сообщений.
    """
    logging.info("Бот запущен и готов к работе.")
    bot.polling(none_stop=True, interval=1, timeout=60)