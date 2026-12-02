from __future__ import annotations
from functools import lru_cache
from pathlib import Path
from typing import Any
import numpy as np
from scipy.special import expit
from .config import ALLOW_MISSING_ROLE_MODELS
from .model_registry import RoleModelConfig, get_role_model_config


@lru_cache(maxsize=4)
def _load_models_cached(role: str, models_dir: Path | None):
    import fasttext
    from catboost import CatBoostClassifier
    cfg = get_role_model_config(role, models_dir)
    if not cfg.fasttext_path.exists():
        raise FileNotFoundError(f"Не найден fastText для роли {role}: {cfg.fasttext_path}")
    if not cfg.catboost_path.exists():
        raise FileNotFoundError(f"Не найден CatBoost для роли {role}: {cfg.catboost_path}")
    ft_model = fasttext.load_model(str(cfg.fasttext_path))
    cb_model = CatBoostClassifier()
    cb_model.load_model(str(cfg.catboost_path))
    return cfg, ft_model, cb_model


def encode_texts(texts: list[str], ft_model: Any) -> np.ndarray:
    return np.vstack([ft_model.get_sentence_vector(str(t)) for t in texts]).astype(np.float32)


def _calibrate(raw_score: float, cfg: RoleModelConfig) -> float:
    return float(expit(cfg.calib_a * raw_score + cfg.calib_b))


def predict_importance(text: str, role: str = "student", *, models_dir: Path | None = None) -> dict[str, Any]:
    role = (role or "student").strip().lower()
    try:
        if not text:
            raise ValueError("У письма нет темы и текста")
        cfg, ft_model, cb_model = _load_models_cached(role, models_dir)
        X = encode_texts([text], ft_model)
        raw_score = float(cb_model.predict_proba(X)[0, 1])
        score = _calibrate(raw_score, cfg)
        label = int(score >= cfg.threshold)
        return {"role": role, "ml_available": True, "ml_label": label, "ml_score": score, "ml_raw_score": raw_score, "ml_threshold": cfg.threshold, "ml_error": ""}
    except Exception as e:
        if not ALLOW_MISSING_ROLE_MODELS:
            raise
        return {"role": role, "ml_available": False, "ml_label": None, "ml_score": None, "ml_raw_score": None, "ml_threshold": None, "ml_error": type(e).__name__}


def predict_importance_tuple(text: str, role: str = "student") -> tuple[int, float]:
    res = predict_importance(text, role=role)
    return int(res.get("ml_label") or 0), float(res.get("ml_score") or 0.0)
