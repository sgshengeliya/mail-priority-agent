from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from .crypto import decrypt_secret, encrypt_secret
from .db import connect, init_db
from .domain import UserProfile


@dataclass
class MailAccount:
    user_id: int
    imap_host: str
    imap_port: int
    mail_login: str
    mail_password: str
    mailbox: str = "INBOX"
    window_minutes: int = 30

    @property
    def is_configured(self) -> bool:
        return bool(self.imap_host and self.mail_login and self.mail_password and self.mailbox)


def _loads_list(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        data = json.loads(value)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    return [str(x).strip() for x in data if str(x).strip()]


def _dumps_list(values: list[str]) -> str:
    return json.dumps([str(x).strip() for x in values if str(x).strip()], ensure_ascii=False)


def get_or_create_user(chat: dict[str, Any]) -> dict[str, Any]:
    init_db()
    chat_id = str(chat.get("id"))
    username = chat.get("username") or ""
    first_name = chat.get("first_name") or chat.get("title") or ""

    with connect() as con:
        row = con.execute(
            "SELECT * FROM users WHERE telegram_chat_id = ?", (chat_id,)
        ).fetchone()
        if row is None:
            cur = con.execute(
                """
                INSERT INTO users (telegram_chat_id, telegram_username, first_name)
                VALUES (?, ?, ?)
                """,
                (chat_id, username, first_name),
            )
            user_id = int(cur.lastrowid)
            con.execute("INSERT INTO user_profiles (user_id) VALUES (?)", (user_id,))
            con.execute("INSERT INTO processing_state (user_id) VALUES (?)", (user_id,))
            con.execute("INSERT INTO mail_accounts (user_id) VALUES (?)", (user_id,))
        else:
            user_id = int(row["id"])
            con.execute(
                """
                UPDATE users
                SET telegram_username = ?, first_name = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (username, first_name, user_id),
            )
        row = con.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row)


def get_user_by_chat_id(chat_id: int | str) -> dict[str, Any] | None:
    init_db()
    with connect() as con:
        row = con.execute(
            "SELECT * FROM users WHERE telegram_chat_id = ?", (str(chat_id),)
        ).fetchone()
        return dict(row) if row else None


def list_active_users() -> list[dict[str, Any]]:
    init_db()
    with connect() as con:
        rows = con.execute(
            "SELECT * FROM users WHERE is_active = 1 ORDER BY id"
        ).fetchall()
        return [dict(r) for r in rows]


def set_role(chat_id: int | str, role: str) -> None:
    role = role.strip().lower()
    if role not in {"student", "teacher"}:
        raise ValueError("role должен быть student или teacher")
    user = get_user_by_chat_id(chat_id)
    if not user:
        raise RuntimeError("Пользователь не найден. Сначала отправь /start")
    with connect() as con:
        con.execute(
            "UPDATE users SET role = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (role, user["id"]),
        )


def set_active(chat_id: int | str, is_active: bool) -> None:
    user = get_user_by_chat_id(chat_id)
    if not user:
        return
    with connect() as con:
        con.execute(
            "UPDATE users SET is_active = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (1 if is_active else 0, user["id"]),
        )


def delete_user(chat_id: int | str) -> None:
    user = get_user_by_chat_id(chat_id)
    if not user:
        return
    with connect() as con:
        con.execute("DELETE FROM users WHERE id = ?", (user["id"],))


def get_profile_for_user_id(user_id: int) -> UserProfile:
    with connect() as con:
        u = con.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
        p = con.execute("SELECT * FROM user_profiles WHERE user_id = ?", (user_id,)).fetchone()
    role = str(u["role"] if u else "student")
    data = {
        "role": role,
        "custom_importance_rules": p["custom_importance_rules"] if p else "",
        "important_examples": _loads_list(p["important_examples_json"] if p else "[]"),
        "not_important_examples": _loads_list(p["not_important_examples_json"] if p else "[]"),
    }
    return UserProfile.from_dict(data, default_role=role)


def get_profile(chat_id: int | str) -> UserProfile:
    user = get_user_by_chat_id(chat_id)
    if not user:
        raise RuntimeError("Пользователь не найден")
    return get_profile_for_user_id(int(user["id"]))


def set_rules(chat_id: int | str, rules: str) -> None:
    user = get_user_by_chat_id(chat_id)
    if not user:
        raise RuntimeError("Пользователь не найден")
    with connect() as con:
        con.execute(
            """
            UPDATE user_profiles
            SET custom_importance_rules = ?, updated_at = CURRENT_TIMESTAMP
            WHERE user_id = ?
            """,
            (rules.strip(), user["id"]),
        )


def add_example(chat_id: int | str, kind: str, text: str) -> None:
    user = get_user_by_chat_id(chat_id)
    if not user:
        raise RuntimeError("Пользователь не найден")
    column = "important_examples_json" if kind == "important" else "not_important_examples_json"
    with connect() as con:
        row = con.execute(
            f"SELECT {column} FROM user_profiles WHERE user_id = ?", (user["id"],)
        ).fetchone()
        values = _loads_list(row[column] if row else "[]")
        values.append(text.strip())
        con.execute(
            f"""
            UPDATE user_profiles
            SET {column} = ?, updated_at = CURRENT_TIMESTAMP
            WHERE user_id = ?
            """,
            (_dumps_list(values), user["id"]),
        )


def clear_examples(chat_id: int | str, kind: str) -> None:
    user = get_user_by_chat_id(chat_id)
    if not user:
        raise RuntimeError("Пользователь не найден")
    column = "important_examples_json" if kind == "important" else "not_important_examples_json"
    with connect() as con:
        con.execute(
            f"UPDATE user_profiles SET {column} = '[]', updated_at = CURRENT_TIMESTAMP WHERE user_id = ?",
            (user["id"],),
        )


def reset_profile(chat_id: int | str) -> None:
    user = get_user_by_chat_id(chat_id)
    if not user:
        return
    with connect() as con:
        con.execute("UPDATE users SET role = 'student', updated_at = CURRENT_TIMESTAMP WHERE id = ?", (user["id"],))
        con.execute(
            """
            UPDATE user_profiles
            SET custom_importance_rules = '',
                important_examples_json = '[]',
                not_important_examples_json = '[]',
                updated_at = CURRENT_TIMESTAMP
            WHERE user_id = ?
            """,
            (user["id"],),
        )


def update_mail_field(chat_id: int | str, field: str, value: str | int) -> None:
    allowed = {"imap_host", "imap_port", "mail_login", "mailbox", "window_minutes"}
    if field not in allowed:
        raise ValueError(f"Недопустимое поле: {field}")
    user = get_user_by_chat_id(chat_id)
    if not user:
        raise RuntimeError("Пользователь не найден")
    with connect() as con:
        con.execute(
            f"UPDATE mail_accounts SET {field} = ?, updated_at = CURRENT_TIMESTAMP WHERE user_id = ?",
            (value, user["id"]),
        )


def set_mail_password(chat_id: int | str, password: str) -> None:
    user = get_user_by_chat_id(chat_id)
    if not user:
        raise RuntimeError("Пользователь не найден")
    encrypted = encrypt_secret(password)
    with connect() as con:
        con.execute(
            """
            UPDATE mail_accounts
            SET encrypted_mail_password = ?, updated_at = CURRENT_TIMESTAMP
            WHERE user_id = ?
            """,
            (encrypted, user["id"]),
        )


def get_mail_account_for_user_id(user_id: int) -> MailAccount | None:
    with connect() as con:
        row = con.execute(
            "SELECT * FROM mail_accounts WHERE user_id = ?", (user_id,)
        ).fetchone()
    if not row:
        return None
    password = decrypt_secret(row["encrypted_mail_password"]) if row["encrypted_mail_password"] else ""
    account = MailAccount(
        user_id=int(row["user_id"]),
        imap_host=row["imap_host"] or "",
        imap_port=int(row["imap_port"] or 993),
        mail_login=row["mail_login"] or "",
        mail_password=password,
        mailbox=row["mailbox"] or "INBOX",
        window_minutes=int(row["window_minutes"] or 30),
    )
    return account


def get_mail_account(chat_id: int | str) -> MailAccount | None:
    user = get_user_by_chat_id(chat_id)
    if not user:
        return None
    return get_mail_account_for_user_id(int(user["id"]))


def get_seen_uids(user_id: int) -> set[str]:
    with connect() as con:
        row = con.execute(
            "SELECT seen_uids_json FROM processing_state WHERE user_id = ?", (user_id,)
        ).fetchone()
    return set(_loads_list(row["seen_uids_json"] if row else "[]"))


def mark_seen_uids(user_id: int, uids: list[str]) -> None:
    seen = get_seen_uids(user_id)
    seen.update(str(x) for x in uids)
    # Keep state bounded. IMAP UIDs are strings but usually numeric.
    def sort_key(x: str):
        try:
            return int(x)
        except ValueError:
            return x
    compact = sorted(seen, key=sort_key)[-5000:]
    with connect() as con:
        con.execute(
            """
            INSERT INTO processing_state (user_id, seen_uids_json, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id) DO UPDATE SET
              seen_uids_json = excluded.seen_uids_json,
              updated_at = CURRENT_TIMESTAMP
            """,
            (user_id, _dumps_list(compact)),
        )


def profile_text(chat_id: int | str) -> str:
    user = get_user_by_chat_id(chat_id)
    if not user:
        return "Профиль еще не создан. Отправь /start."
    profile = get_profile_for_user_id(int(user["id"]))
    account = get_mail_account_for_user_id(int(user["id"]))

    important_text = "\n".join(f"{i}. {x}" for i, x in enumerate(profile.important_examples, 1)) or "не заданы"
    not_important_text = "\n".join(f"{i}. {x}" for i, x in enumerate(profile.not_important_examples, 1)) or "не заданы"
    rules = profile.custom_importance_rules or "не заданы"

    if account:
        mail_status = (
            f"host: {account.imap_host or 'не задан'}\n"
            f"login: {account.mail_login or 'не задан'}\n"
            f"mailbox: {account.mailbox}\n"
            f"window_minutes: {account.window_minutes}\n"
            f"password: {'задан' if account.mail_password else 'не задан'}"
        )
    else:
        mail_status = "не настроена"

    active = "да" if int(user.get("is_active", 1)) == 1 else "нет"
    return (
        "⚙️ Текущий профиль\n\n"
        f"Активен: {active}\n"
        f"Роль: {profile.role}\n\n"
        f"Почта:\n{mail_status}\n\n"
        f"Пользовательские правила:\n{rules}\n\n"
        f"Примеры важных писем:\n{important_text}\n\n"
        f"Примеры неважных писем:\n{not_important_text}"
    )
