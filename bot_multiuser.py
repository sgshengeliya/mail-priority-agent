from __future__ import annotations

import json
import time
from typing import Any

import requests

from app.config import BOT_POLL_TIMEOUT, TELEGRAM_TIMEOUT, TG_BOT_TOKEN
from app.db import init_db
from app.imap_client import test_imap_login
from app.telegram_client import send_message_to
from app.user_store import (
    add_example,
    clear_examples,
    delete_user,
    get_mail_account,
    get_or_create_user,
    get_user_by_chat_id,
    profile_text,
    reset_profile,
    set_active,
    set_mail_password,
    set_role,
    set_rules,
    update_mail_field,
)

HELP_TEXT = """
Я бот для персональной обработки корпоративной почты.

Первичная настройка:
/start — создать профиль
/student — выбрать роль студента
/teacher — выбрать роль преподавателя
/profile — показать настройки

Настройка почты:
/set_imap_host imap.yandex.ru
/set_imap_port 993
/set_mail_login user@example.com
/set_mail_password пароль_приложения
/set_mailbox INBOX
/set_window 30
/test_mail — проверить IMAP-подключение

Кастомизация важности:
/rules текст правил
/clear_rules
/important пример важного письма
/notimportant пример неважного письма
/clear_important
/clear_notimportant
/reset_profile — сбросить роль, правила и примеры

Управление:
/pause — приостановить обработку почты
/resume — возобновить обработку
/delete_me — удалить профиль и почтовые настройки
/help — показать помощь
""".strip()


def api_url(method: str) -> str:
    if not TG_BOT_TOKEN:
        raise RuntimeError("Не задан TG_BOT_TOKEN в .env")
    return f"https://api.telegram.org/bot{TG_BOT_TOKEN}/{method}"


def parse_command(text: str) -> tuple[str, str]:
    text = (text or "").strip()
    if not text:
        return "", ""
    parts = text.split(maxsplit=1)
    command = parts[0].lower().strip()
    arg = parts[1].strip() if len(parts) > 1 else ""
    if "@" in command:
        command = command.split("@", 1)[0]
    return command, arg


def send(chat_id: int | str, text: str) -> None:
    send_message_to(chat_id, text)


def require_user(chat: dict[str, Any]) -> dict[str, Any]:
    return get_or_create_user(chat)


def handle_message(message: dict[str, Any]) -> None:
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    if chat_id is None:
        return
    text = message.get("text") or ""
    command, arg = parse_command(text)

    if command in {"/start", "/help"}:
        require_user(chat)
        send(chat_id, HELP_TEXT)
        return

    # Create profile lazily for any command.
    require_user(chat)

    if command == "/profile":
        send(chat_id, profile_text(chat_id))
        return

    if command in {"/student", "/teacher"}:
        role = command.replace("/", "")
        set_role(chat_id, role)
        send(chat_id, f"✅ Роль обновлена: {role}")
        return

    if command == "/role":
        role_raw = arg.lower().strip()
        role_map = {
            "student": "student",
            "студент": "student",
            "teacher": "teacher",
            "преподаватель": "teacher",
            "препод": "teacher",
        }
        role = role_map.get(role_raw)
        if role is None:
            send(chat_id, "Использование: /role student или /role teacher. Можно также /student или /teacher")
            return
        set_role(chat_id, role)
        send(chat_id, f"✅ Роль обновлена: {role}")
        return

    if command == "/set_imap_host":
        if not arg:
            send(chat_id, "Использование: /set_imap_host imap.yandex.ru")
            return
        update_mail_field(chat_id, "imap_host", arg)
        send(chat_id, "✅ IMAP host сохранен.")
        return

    if command == "/set_imap_port":
        try:
            port = int(arg)
        except ValueError:
            send(chat_id, "Использование: /set_imap_port 993")
            return
        update_mail_field(chat_id, "imap_port", port)
        send(chat_id, "✅ IMAP port сохранен.")
        return

    if command == "/set_mail_login":
        if not arg:
            send(chat_id, "Использование: /set_mail_login user@example.com")
            return
        update_mail_field(chat_id, "mail_login", arg)
        send(chat_id, "✅ Логин почты сохранен.")
        return

    if command == "/set_mail_password":
        if not arg:
            send(chat_id, "Использование: /set_mail_password пароль_приложения")
            return
        set_mail_password(chat_id, arg)
        send(chat_id, "✅ Пароль почты сохранен в зашифрованном виде. Лучше использовать пароль приложения, а не основной пароль аккаунта.")
        return

    if command == "/set_mailbox":
        if not arg:
            send(chat_id, "Использование: /set_mailbox INBOX")
            return
        update_mail_field(chat_id, "mailbox", arg)
        send(chat_id, "✅ Mailbox сохранен.")
        return

    if command == "/set_window":
        try:
            minutes = int(arg)
            if minutes < 1 or minutes > 10080:
                raise ValueError
        except ValueError:
            send(chat_id, "Использование: /set_window 30. Значение от 1 до 10080 минут.")
            return
        update_mail_field(chat_id, "window_minutes", minutes)
        send(chat_id, f"✅ Окно поиска писем сохранено: {minutes} мин.")
        return

    if command == "/test_mail":
        account = get_mail_account(chat_id)
        if not account or not account.is_configured:
            send(chat_id, "Почта настроена не полностью. Нужны /set_imap_host, /set_mail_login, /set_mail_password")
            return
        try:
            res = test_imap_login(
                imap_host=account.imap_host,
                imap_port=account.imap_port,
                mail_login=account.mail_login,
                mail_password=account.mail_password,
                mailbox=account.mailbox,
            )
            if res.get("ok"):
                send(chat_id, f"✅ IMAP работает. Mailbox: {res['mailbox']}. Сообщений: {res['messages']}")
            else:
                send(chat_id, f"❌ IMAP не прошел проверку: {res.get('error')}")
        except Exception as exc:
            send(chat_id, f"❌ IMAP ошибка: {type(exc).__name__}: {exc}")
        return

    if command == "/rules":
        if not arg:
            send(chat_id, "Использование: /rules Все письма от деканата считать важными...")
            return
        set_rules(chat_id, arg)
        send(chat_id, "✅ Пользовательские правила обновлены.")
        return

    if command == "/clear_rules":
        set_rules(chat_id, "")
        send(chat_id, "✅ Пользовательские правила очищены.")
        return

    if command == "/important":
        if not arg:
            send(chat_id, "Использование: /important текст примера важного письма")
            return
        add_example(chat_id, "important", arg)
        send(chat_id, "✅ Пример важного письма добавлен.")
        return

    if command == "/notimportant":
        if not arg:
            send(chat_id, "Использование: /notimportant текст примера неважного письма")
            return
        add_example(chat_id, "not_important", arg)
        send(chat_id, "✅ Пример неважного письма добавлен.")
        return

    if command == "/clear_important":
        clear_examples(chat_id, "important")
        send(chat_id, "✅ Примеры важных писем очищены.")
        return

    if command == "/clear_notimportant":
        clear_examples(chat_id, "not_important")
        send(chat_id, "✅ Примеры неважных писем очищены.")
        return

    if command == "/reset_profile":
        reset_profile(chat_id)
        send(chat_id, "✅ Профиль сброшен: роль student, правила и примеры очищены.")
        return

    if command == "/pause":
        set_active(chat_id, False)
        send(chat_id, "⏸ Обработка почты приостановлена.")
        return

    if command == "/resume":
        set_active(chat_id, True)
        send(chat_id, "▶️ Обработка почты возобновлена.")
        return

    if command == "/delete_me":
        delete_user(chat_id)
        send(chat_id, "🗑 Профиль, правила и почтовые настройки удалены.")
        return

    send(chat_id, "Не понял команду. Напиши /help")


def run_polling() -> None:
    init_db()
    print("Multi-user Telegram bot polling started. Press Ctrl+C to stop.")
    offset: int | None = None

    while True:
        try:
            params: dict[str, Any] = {
                "timeout": BOT_POLL_TIMEOUT,
                "allowed_updates": json.dumps(["message"]),
            }
            if offset is not None:
                params["offset"] = offset

            resp = requests.get(api_url("getUpdates"), params=params, timeout=BOT_POLL_TIMEOUT + 15)
            resp.raise_for_status()
            payload = resp.json()

            for update in payload.get("result", []):
                offset = int(update["update_id"]) + 1
                message = update.get("message")
                if message:
                    handle_message(message)

        except KeyboardInterrupt:
            print("\nBot stopped.")
            break
        except Exception as exc:
            print("Telegram polling error:", type(exc).__name__)
            time.sleep(5)


if __name__ == "__main__":
    run_polling()
