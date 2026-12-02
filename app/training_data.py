import re
from pathlib import Path

import pandas as pd

from .preprocess import clear_text, preprocess_for_model
from .thread_merger import normalize_subject

SPLITS = ("train", "calibration", "validation", "test")
GROUP_KEYS = ("thread_id", "subject_key", "fingerprint")
TEXT_FIELDS = ("subject", "text_plain", "text_html")
NUMBER = re.compile(r"\b\d+\b")


def load_emails(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    if not {"date", "is_important"}.issubset(frame) or not set(TEXT_FIELDS).intersection(frame):
        raise ValueError("CSV должен содержать date, is_important и хотя бы одно текстовое поле")
    frame = frame.reindex(
        columns=["date", "is_important", "thread_id", *TEXT_FIELDS], fill_value="",
    )
    frame["date"] = pd.to_datetime(frame["date"], format="mixed", utc=True, errors="coerce")
    labels = pd.to_numeric(frame["is_important"], errors="coerce")
    if frame["date"].isna().any() or not labels.isin([0, 1]).all():
        raise ValueError("Нужны корректные даты и бинарные метки is_important (0 или 1)")
    frame["label"] = labels.astype(int)
    frame["thread_id"] = frame["thread_id"].str.strip()
    frame["text"] = [
        preprocess_for_model(subject, plain, html)
        for subject, plain, html in frame.loc[:, list(TEXT_FIELDS)].itertuples(index=False, name=None)
    ]
    frame["subject_key"] = frame["subject"].map(
        lambda value: NUMBER.sub("номер", clear_text(normalize_subject(value)))
    )
    frame["fingerprint"] = frame["text"].str.replace(NUMBER, "номер", regex=True)
    return frame.loc[frame["text"].ne("")].sort_values("date", kind="stable").reset_index(drop=True)


def temporal_splits(frame: pd.DataFrame) -> tuple[dict[str, pd.DataFrame], dict]:
    if len(frame) < 20:
        raise ValueError("Для четырёх временных выборок нужны хотя бы 20 писем")
    boundaries = [frame["date"].iloc[int(len(frame) * fraction)] for fraction in (0.55, 0.70, 0.85)]
    if len(set(boundaries)) != 3:
        raise ValueError("У писем недостаточно различных дат для разбиения по времени")
    calibration, validation, test = boundaries
    dates = frame["date"]
    chunks = {
        "train": frame.loc[dates.lt(calibration)],
        "calibration": frame.loc[dates.ge(calibration) & dates.lt(validation)],
        "validation": frame.loc[dates.ge(validation) & dates.lt(test)],
        "test": frame.loc[dates.ge(test)],
    }

    # Keep whole threads and templates on the latest side of a boundary.
    seen = {key: set() for key in GROUP_KEYS}
    splits = {}
    summary = {}
    for name in reversed(SPLITS):
        chunk = chunks[name]
        copies = pd.Series(False, index=chunk.index)
        for key in GROUP_KEYS:
            copies |= chunk[key].isin(seen[key])
            seen[key].update(value for value in chunk[key] if value)
        kept = chunk.loc[~copies].drop_duplicates(subset="fingerprint", keep="last")
        if kept["label"].nunique() != 2:
            raise ValueError(f"{name}: после исключения повторов нужны письма обоих классов")
        splits[name] = kept
        summary[name] = {
            "rows": len(kept),
            "important": int(kept["label"].sum()),
            "removed": len(chunk) - len(kept),
            "first_date": kept["date"].min().isoformat(),
            "last_date": kept["date"].max().isoformat(),
        }
    return {name: splits[name] for name in SPLITS}, {name: summary[name] for name in SPLITS}
