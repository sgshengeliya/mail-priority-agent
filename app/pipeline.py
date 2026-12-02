from __future__ import annotations
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from .classifier import predict_importance
from .config import DELIVERY_MODE, OUTBOX_DIR, WINDOW_MINUTES, validate_required
from .formatter import format_telegram_message
from .imap_client import fetch_recent_emails
from .llm_clients import LLMClient
from .logging_summary import summarize_run
from .outbox_client import save_to_outbox
from .preprocess import preprocess_for_model
from .state import load_state, mark_seen, save_state
from .telegram_client import send_message
from .thread_merger import merge_email_threads
from .triage_agent import triage_and_summarize
from .user_profile import load_user_profile


def _email_uids(emails: list[dict[str, Any]]) -> list[str]:
    return [str(m["uid"]) for m in emails if m.get("uid") is not None]


def enrich_with_ml(
    emails: list[dict[str, Any]], role: str, *, models_dir: Path | None = None,
) -> list[dict[str, Any]]:
    enriched = []
    for thread in emails:
        scores = []
        for mail in thread.get("source_emails") or [thread]:
            text = preprocess_for_model(
                mail.get("subject"), mail.get("text_plain") or mail.get("body"), mail.get("text_html"),
            )
            scores.append(predict_importance(text, role=role, models_dir=models_dir))
        available = [score for score in scores if score["ml_available"]]
        best = max(available, key=lambda score: score["ml_score"], default=scores[0])
        if best["ml_label"] != 1 and len(available) < len(scores):
            best = next(score for score in scores if not score["ml_available"])
        enriched.append({**thread, **best})
    return enriched


def process_email_batch(
    emails: list[dict[str, Any]], window_minutes: int = WINDOW_MINUTES,
    role_override: str | None = None, profile_path: str | None = None,
    *, llm_client: LLMClient | None = None, models_dir: Path | None = None,
) -> dict[str, Any]:
    profile = load_user_profile(path=profile_path, role_override=role_override)
    threads = merge_email_threads(emails)
    enriched = enrich_with_ml(threads, role=profile.role, models_dir=models_dir)
    triage = triage_and_summarize(enriched, profile, llm_client=llm_client)
    tg_text = format_telegram_message(triage, window_minutes=window_minutes, new_total=len(emails))
    important_items = [x for x in triage.get("items", []) if x.get("is_important") is True]
    return {"status": "ok", "role": profile.role, "window_minutes": window_minutes, "new_total": len(emails), "thread_total": len(threads), "important_count": len(important_items), "important_ids": [x.get("id") for x in important_items], "emails": enriched, "triage": triage, "summary": triage.get("digest", ""), "tg_text": tg_text}


def run_once(role_override: str | None = None, profile_path: str | None = None):
    validate_required(require_imap=True)
    state = load_state(); seen = set(str(x) for x in state.get("seen_uids", []))
    mails = fetch_recent_emails(minutes=WINDOW_MINUTES)
    mails = [m for m in mails if str(m["uid"]) not in seen]
    if not mails:
        return {"status": "ok", "msg": "Нет новых писем в окне или всё уже обработано."}
    result = process_email_batch(mails, window_minutes=WINDOW_MINUTES, role_override=role_override, profile_path=profile_path)
    if DELIVERY_MODE == "telegram":
        if result["tg_text"].strip():
            send_message(result["tg_text"])
            result["status"] = "sent"
    else:
        save_to_outbox(text=result["tg_text"], payload=result, outbox_dir=OUTBOX_DIR)
        result["status"] = "saved_to_outbox"
    mark_seen(state, _email_uids(mails)); save_state(state)
    return result


def run_forever(role_override: str | None = None, profile_path: str | None = None):
    while True:
        try:
            result = run_once(role_override=role_override, profile_path=profile_path)
            print(datetime.now().isoformat(), summarize_run(result))
        except Exception as e:
            print(datetime.now().isoformat(), "ERROR:", type(e).__name__)
        time.sleep(WINDOW_MINUTES * 60)
