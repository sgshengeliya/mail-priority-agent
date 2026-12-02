from typing import Any


SAFE_RESULT_FIELDS = (
    "status", "reason", "role", "window_minutes", "new_total", "thread_total", "important_count"
)


def summarize_run(result: dict[str, Any]) -> dict[str, Any]:
    """Return operational fields suitable for a log entry."""
    summary = {field: result[field] for field in SAFE_RESULT_FIELDS if field in result}
    if "triage" in result:
        summary["llm_fallback"] = bool(result["triage"].get("llm_fallback"))
    if "error_type" in result:
        summary["error_type"] = result["error_type"]
    return summary
