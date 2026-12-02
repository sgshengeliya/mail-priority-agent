def format_telegram_message(result: dict, window_minutes: int, new_total: int) -> str:
    items = result.get("items") or []
    important = [x for x in items if x.get("is_important") is True]
    needs_review = any(item.get("is_important") is None for item in items)
    if not important and not needs_review:
        return ""
    digest = (result.get("digest") or "").strip()
    if not digest:
        return ""
    header = f"📬 Новые письма за {window_minutes} мин: {new_total}\n⚠️ Важных: {len(important)}"
    if result.get("llm_fallback"):
        header += "\n⚠️ Использован fallback без корректного ответа LLM"
    return f"{header}\n\n{digest}".strip()
