from __future__ import annotations

import requests
from .config import TELEGRAM_TIMEOUT, TG_BOT_TOKEN, TG_CHAT_ID


def send_message_to(chat_id: int | str, text: str):
    if not TG_BOT_TOKEN:
        raise RuntimeError("Не задан TG_BOT_TOKEN в .env")
    url = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage"
    resp = requests.post(
        url,
        json={"chat_id": str(chat_id), "text": text, "disable_web_page_preview": True},
        timeout=TELEGRAM_TIMEOUT,
    )
    resp.raise_for_status()
    return resp.json()


def send_message(text: str):
    if not TG_CHAT_ID:
        raise RuntimeError("Не задан TG_CHAT_ID в .env")
    return send_message_to(TG_CHAT_ID, text)
