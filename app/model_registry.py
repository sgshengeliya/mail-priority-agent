from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from .config import (
    CALIB_A_STUDENT,
    CALIB_A_TEACHER,
    CALIB_B_STUDENT,
    CALIB_B_TEACHER,
    IMPORTANT_THRESHOLD_STUDENT,
    IMPORTANT_THRESHOLD_TEACHER,
    MODELS_DIR,
)
from .preprocess import PREPROCESS_VERSION


@dataclass(frozen=True)
class RoleModelConfig:
    role: str
    fasttext_path: Path
    catboost_path: Path
    threshold: float
    calib_a: float
    calib_b: float


def _first_existing(paths: list[Path]) -> Path:
    return next((path for path in paths if path.is_file()), paths[0])


def _read_calibration(metadata: dict) -> tuple[float, float, float]:
    threshold = float(metadata["threshold"])
    slope = float(metadata["calibrator_coef"])
    intercept = float(metadata["calibrator_intercept"])
    if not (0 <= threshold <= 1 and math.isfinite(slope) and math.isfinite(intercept)):
        raise ValueError("Некорректные порог или коэффициенты калибровки")
    return threshold, slope, intercept


def get_role_model_config(role: str, models_dir: Path | None = None) -> RoleModelConfig:
    role = (role or "student").strip().lower()
    if role not in {"student", "teacher"}:
        raise ValueError("role должен быть 'student' или 'teacher'")

    root = MODELS_DIR if models_dir is None else models_dir
    role_dir = root / role
    manifest = role_dir / "model.json"
    if manifest.is_file():
        metadata = json.loads(manifest.read_text(encoding="utf-8"))
        name = metadata["artifact_dir"]
        if (
            metadata["format"] != 1
            or metadata["preprocess"] != PREPROCESS_VERSION
            or not isinstance(name, str)
            or not name.startswith("run-")
            or Path(name).name != name
        ):
            raise ValueError("Несовместимый метафайл модели")
        artifact_dir = role_dir / name
        return RoleModelConfig(
            role, artifact_dir / "fasttext.bin", artifact_dir / "catboost.cbm",
            *_read_calibration(metadata),
        )

    fasttext = [role_dir / "fasttext.bin", role_dir / "fasttext_unsup.bin"]
    catboost = [role_dir / "catboost.cbm", role_dir / "catboost_final.cbm"]
    if role == "student":
        fasttext.append(root / "fasttext_unsup.bin")
        catboost.append(root / "catboost_final.cbm")
        calibration = (IMPORTANT_THRESHOLD_STUDENT, CALIB_A_STUDENT, CALIB_B_STUDENT)
    else:
        fasttext.append(role_dir / "fasttext_unsup_tutor.bin")
        catboost.append(role_dir / "catboost_final_tutor.cbm")
        calibration = (IMPORTANT_THRESHOLD_TEACHER, CALIB_A_TEACHER, CALIB_B_TEACHER)
        legacy = role_dir / "meta_tutor.json"
        if legacy.is_file():
            calibration = _read_calibration(json.loads(legacy.read_text(encoding="utf-8")))
    return RoleModelConfig(role, _first_existing(fasttext), _first_existing(catboost), *calibration)
