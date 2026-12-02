from __future__ import annotations
import re
from collections import OrderedDict
from email.utils import parseaddr
from .preprocess import clean_text, get_email_body


def normalize_subject(subject: str | None) -> str:
    s = clean_text(subject).lower()
    while True:
        s2 = re.sub(r"^(re|fw|fwd|ответ|пересл):\s*", "", s, flags=re.I)
        if s2 == s:
            break
        s = s2
    return re.sub(r"\s+", " ", s).strip()


def _sender_domain(from_: str | None) -> str:
    _, addr = parseaddr(from_ or "")
    if "@" in addr:
        return addr.split("@", 1)[1].lower()
    return clean_text(from_).lower()


def _thread_key(m: dict) -> str:
    subj = normalize_subject(m.get("subject"))
    if not subj:
        return f"uid:{m.get('uid') or id(m)}"
    return f"subject:{subj}|domain:{_sender_domain(m.get('from'))}"


def merge_email_threads(emails: list[dict]) -> list[dict]:
    groups: OrderedDict[str, list[dict]] = OrderedDict()
    for m in emails:
        groups.setdefault(_thread_key(m), []).append(m)
    merged: list[dict] = []
    for idx, (_, items) in enumerate(groups.items(), 1):
        if len(items) == 1:
            m = dict(items[0])
            uid = str(m.get("uid") or f"thread_{idx}")
            m["id"] = uid
            m["thread_id"] = uid
            m["uids"] = [uid]
            m["source_emails"] = items
            if "text_plain" not in m and "body" in m:
                m["text_plain"] = m.get("body") or ""
            merged.append(m)
            continue
        uids = [str(x.get("uid") or "") for x in items if x.get("uid") is not None]
        subjects = [clean_text(x.get("subject")) for x in items if clean_text(x.get("subject"))]
        senders, dates, body_parts = [], [], []
        for j, x in enumerate(items, 1):
            sender = clean_text(x.get("from"))
            date = clean_text(x.get("date"))
            if sender and sender not in senders:
                senders.append(sender)
            if date:
                dates.append(date)
            body_parts.append(f"--- Сообщение {j}; uid={x.get('uid')}; from={sender}; date={date} ---\n{get_email_body(x)}")
        thread_id = "+".join(uids) if uids else f"thread_{idx}"
        merged.append({"id": thread_id, "thread_id": thread_id, "uid": thread_id, "uids": uids, "from": "; ".join(senders), "date": dates[-1] if dates else None, "dates": dates, "subject": subjects[0] if subjects else "Без темы", "text_plain": "\n\n".join(body_parts), "text_html": "", "source_emails": items, "merged_count": len(items)})
    return merged
