from __future__ import annotations

import imaplib
import ssl
from datetime import datetime, timedelta, timezone
from typing import Any

from .config import IMAP_HOST, IMAP_PORT, MAILBOX, MAIL_LOGIN, MAIL_PASSWORD, TAIL_UIDS_TO_CHECK
from .email_parser import parse_imap_message


def fetch_recent_emails_for_account(
    *,
    imap_host: str,
    imap_port: int,
    mail_login: str,
    mail_password: str,
    mailbox: str = "INBOX",
    minutes: int = 30,
    tail_uids: int | None = None,
) -> list[dict[str, Any]]:
    tail_uids = TAIL_UIDS_TO_CHECK if tail_uids is None else tail_uids
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(minutes=minutes)

    mail = imaplib.IMAP4_SSL(imap_host, imap_port, ssl_context=ssl.create_default_context())
    try:
        mail.login(mail_login, mail_password)
        mail.select(mailbox)
        typ, data = mail.uid("search", None, "ALL")
        uids = data[0].split() if (typ == "OK" and data and data[0]) else []
        selected = uids[-tail_uids:] if tail_uids else uids

        result: list[dict[str, Any]] = []
        for uid in selected:
            typ, msg_data = mail.uid("fetch", uid, "(RFC822)")
            if typ != "OK" or not msg_data or msg_data[0] is None:
                continue
            parsed = parse_imap_message(msg_data[0][1])
            dt = parsed["date"]
            if dt is not None and dt < cutoff:
                continue
            result.append(
                {
                    "uid": uid.decode(),
                    "from": parsed["from"],
                    "date": dt.isoformat() if dt else None,
                    "subject": parsed["subject"],
                    "body": parsed["text_plain"] or parsed["text_html"],
                    "text_plain": parsed["text_plain"],
                    "text_html": parsed["text_html"],
                }
            )
        return result
    finally:
        try:
            mail.logout()
        except Exception:
            pass


def test_imap_login(
    *,
    imap_host: str,
    imap_port: int,
    mail_login: str,
    mail_password: str,
    mailbox: str = "INBOX",
) -> dict[str, Any]:
    mail = imaplib.IMAP4_SSL(imap_host, imap_port, ssl_context=ssl.create_default_context())
    try:
        mail.login(mail_login, mail_password)
        typ, data = mail.select(mailbox)
        if typ != "OK":
            return {"ok": False, "error": f"Не удалось выбрать mailbox {mailbox}: {typ} {data}"}
        count = int(data[0]) if data and data[0] else 0
        return {"ok": True, "mailbox": mailbox, "messages": count}
    finally:
        try:
            mail.logout()
        except Exception:
            pass


def fetch_recent_emails(minutes: int = 30, tail_uids: int | None = None) -> list[dict[str, Any]]:
    if not MAIL_LOGIN or not MAIL_PASSWORD:
        raise RuntimeError("Не заданы MAIL_LOGIN или MAIL_PASSWORD в .env")
    return fetch_recent_emails_for_account(
        imap_host=IMAP_HOST,
        imap_port=IMAP_PORT,
        mail_login=MAIL_LOGIN,
        mail_password=MAIL_PASSWORD,
        mailbox=MAILBOX,
        minutes=minutes,
        tail_uids=tail_uids,
    )
