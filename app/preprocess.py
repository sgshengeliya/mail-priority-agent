import re

PREPROCESS_VERSION = "text_clear_v1"

def clean_text(x: str | None) -> str:
    if not isinstance(x, str):
        return ""
    return re.sub(r"\s+", " ", x).strip()

def strip_html(x: str | None) -> str:
    if not x:
        return ""
    x = re.sub(r"<style.*?</style>", " ", x, flags=re.I | re.S)
    x = re.sub(r"<script.*?</script>", " ", x, flags=re.I | re.S)
    x = re.sub(r"<[^>]+>", " ", x)
    return clean_text(x)

def get_email_body(m: dict) -> str:
    return clean_text(m.get("text_plain")) or clean_text(m.get("body")) or strip_html(m.get("text_html"))

def build_text(subject: str | None, text_plain: str | None, text_html: str | None) -> str:
    subj = clean_text(subject)
    body = clean_text(text_plain) or clean_text(text_html)
    if not (subj or body):
        return ""
    return f"SUBJECT: {subj}\nBODY: {body}"

def clear_text(text: str) -> str:
    text = (text or "").lower()
    text = re.sub(r"[^\w\s]", " ", text)
    text = text.replace("\n", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()

def preprocess_for_model(subject: str | None, text_plain: str | None, text_html: str | None) -> str:
    return clear_text(build_text(subject, text_plain, text_html))
