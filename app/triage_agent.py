from __future__ import annotations
import json, re
from typing import Any
from .domain import UserProfile
from .llm_clients import LLMClient, get_llm_client
from .prompt_builder import build_triage_messages
from .preprocess import clean_text


def _extract_json(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.I)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            return json.loads(text[start:end + 1])
        raise


def _mail_id(message: dict[str, Any]) -> str:
    return str(message.get("id") or message.get("thread_id") or message.get("uid"))


def _fallback_result(emails: list[dict[str, Any]], error: str = "") -> dict[str, Any]:
    items = []
    for m in emails:
        ml_label = m.get("ml_label")
        subject = clean_text(m.get("subject")) or "Без темы"
        items.append({
            "id": _mail_id(m),
            "is_important": None if ml_label is None else ml_label == 1,
            "importance_source": "needs_review" if ml_label is None else "ml_signal",
            "reason": "Запасной режим",
            "summary": subject,
            "action": "проверить вручную" if ml_label != 0 else "нет",
            "deadline": "",
        })
    lines = [
        f"• {item['summary']} ({item['action']})"
        for item in items if item["is_important"] is not False
    ]
    digest = "\n".join(lines) or "Новых важных писем нет."
    return {"items": items, "digest": digest, "llm_fallback": True, "llm_error": error}


def _validate_response(parsed: Any, emails: list[dict[str, Any]]) -> None:
    if not isinstance(parsed, dict) or not isinstance(parsed.get("digest"), str):
        raise ValueError("Ожидался JSON с текстом сводки")
    items = parsed.get("items")
    if not isinstance(items, list) or not all(
        isinstance(item, dict) and isinstance(item.get("id"), str)
        and isinstance(item.get("is_important"), bool)
        for item in items
    ):
        raise ValueError("Ожидались решения по письмам")
    if sorted(item["id"] for item in items) != sorted(_mail_id(email) for email in emails):
        raise ValueError("Ответ должен содержать одно решение на каждое письмо или цепочку")
    if any(item["is_important"] for item in items) and not parsed["digest"].strip():
        raise ValueError("Для важных писем нужна сводка")


def triage_and_summarize(emails: list[dict[str, Any]], profile: UserProfile, llm_client: LLMClient | None = None) -> dict[str, Any]:
    if not emails:
        return {"items": [], "digest": "Новых писем нет.", "llm_fallback": False, "llm_error": ""}
    messages = build_triage_messages(profile, emails)
    try:
        client = llm_client if llm_client is not None else get_llm_client()
        raw = client.generate(messages, json_object=True)
        parsed = _extract_json(raw)
        _validate_response(parsed, emails)
        parsed["llm_fallback"] = False
        parsed["llm_error"] = ""
        return parsed
    except Exception as e:
        return _fallback_result(emails, error=type(e).__name__)
