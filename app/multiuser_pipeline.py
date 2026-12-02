from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .formatter import format_telegram_message
from .imap_client import fetch_recent_emails_for_account
from .pipeline import enrich_with_ml
from .telegram_client import send_message_to
from .thread_merger import merge_email_threads
from .triage_agent import triage_and_summarize
from .user_store import (
    get_mail_account_for_user_id,
    get_profile_for_user_id,
    get_seen_uids,
    list_active_users,
    mark_seen_uids,
)


def _email_uids(emails: list[dict[str, Any]]) -> list[str]:
    return [str(m["uid"]) for m in emails if m.get("uid") is not None]


def process_user_once(user: dict[str, Any], send: bool = True) -> dict[str, Any]:
    user_id = int(user["id"])
    chat_id = str(user["telegram_chat_id"])
    account = get_mail_account_for_user_id(user_id)

    if account is None or not account.is_configured:
        return {
            "status": "skipped",
            "reason": "mail_not_configured",
            "user_id": user_id,
            "chat_id": chat_id,
        }

    profile = get_profile_for_user_id(user_id)
    mails = fetch_recent_emails_for_account(
        imap_host=account.imap_host,
        imap_port=account.imap_port,
        mail_login=account.mail_login,
        mail_password=account.mail_password,
        mailbox=account.mailbox,
        minutes=account.window_minutes,
    )

    seen = get_seen_uids(user_id)
    new_mails = [m for m in mails if str(m["uid"]) not in seen]
    if not new_mails:
        return {
            "status": "ok",
            "msg": "Нет новых писем в окне или всё уже обработано.",
            "user_id": user_id,
            "chat_id": chat_id,
            "new_total": 0,
        }

    threads = merge_email_threads(new_mails)
    enriched = enrich_with_ml(threads, role=profile.role)
    triage = triage_and_summarize(enriched, profile)
    tg_text = format_telegram_message(
        triage,
        window_minutes=account.window_minutes,
        new_total=len(new_mails),
    )
    important_items = [x for x in triage.get("items", []) if x.get("is_important") is True]

    result = {
        "status": "ok",
        "user_id": user_id,
        "chat_id": chat_id,
        "role": profile.role,
        "window_minutes": account.window_minutes,
        "new_total": len(new_mails),
        "thread_total": len(threads),
        "important_count": len(important_items),
        "important_ids": [x.get("id") for x in important_items],
        "emails": enriched,
        "triage": triage,
        "summary": triage.get("digest", ""),
        "tg_text": tg_text,
        "processed_at": datetime.now(timezone.utc).isoformat(),
        "llm_error": triage.get("llm_error", ""),
    }

    if send:
        if tg_text.strip():
            send_message_to(chat_id, tg_text)
            result["status"] = "sent"
        mark_seen_uids(user_id, _email_uids(new_mails))
    return result


def process_all_users_once(send: bool = True) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for user in list_active_users():
        try:
            results.append(process_user_once(user, send=send))
        except Exception as exc:
            results.append(
                {
                    "status": "error",
                    "user_id": user.get("id"),
                    "chat_id": user.get("telegram_chat_id"),
                    "error_type": type(exc).__name__,
                }
            )
    return results
