from .llm_clients import get_llm_client

def llm_summarize(text: str, max_new_tokens: int = 500) -> str:
    return get_llm_client().generate([{"role": "system", "content": "Ты полезный ассистент. Отвечай по-русски кратко и по делу."}, {"role": "user", "content": text}], max_tokens=max_new_tokens)

def fallback_summarize(items):
    lines = []
    for i, m in enumerate(items, 1):
        subj = (m.get("subject") or "").strip(); frm = (m.get("from") or "").strip(); score = m.get("ml_score", m.get("proba", m.get("score")))
        lines.append(f"• #{i} {subj} (от {frm})" + (f" | score={score}" if score is not None else ""))
    return "\n".join(lines).strip()
