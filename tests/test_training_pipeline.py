import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from app.domain import UserProfile
from app.formatter import format_telegram_message
from app.model_registry import get_role_model_config
from app.pipeline import enrich_with_ml
from app.preprocess import PREPROCESS_VERSION, preprocess_for_model
from app.training_data import GROUP_KEYS, temporal_splits
from app.triage_agent import triage_and_summarize


class TrainingPipelineTest(unittest.TestCase):
    def test_time_split_discards_threads_and_templates_seen_later(self):
        size = 40
        frame = pd.DataFrame({
            "date": pd.date_range("2025-01-01", periods=size, tz="UTC"),
            "label": [i % 2 for i in range(size)],
            "thread_id": [f"thread-{i}" for i in range(size)],
            "subject_key": [f"subject-{i}" for i in range(size)],
            "fingerprint": [f"fingerprint-{i}" for i in range(size)],
        })
        frame.loc[0, "thread_id"] = frame.loc[39, "thread_id"]
        frame.loc[1, "subject_key"] = frame.loc[28, "subject_key"]
        frame.loc[23, "fingerprint"] = frame.loc[35, "fingerprint"]
        pieces, summary = temporal_splits(frame)
        self.assertNotIn(0, pieces["train"].index)
        self.assertNotIn(1, pieces["train"].index)
        self.assertNotIn(23, pieces["calibration"].index)
        self.assertEqual(summary["train"]["removed"], 2)
        dates = [part["date"] for part in pieces.values()]
        for earlier, later in zip(dates, dates[1:]):
            self.assertLess(earlier.max(), later.min())
        for key in GROUP_KEYS:
            values = [set(chunk[key]) for chunk in pieces.values()]
            self.assertEqual(sum(map(len, values)), len(set.union(*values)))

    def test_runtime_uses_shared_preprocessing_on_individual_messages(self):
        original = [
            {"subject": "Семинар", "text_plain": "Сдать отчёты!"},
            {"subject": "Расписание", "text_plain": " ", "text_html": "<p>Аудитория</p>"},
        ]
        thread = {"subject": "Общий заголовок", "source_emails": original}
        predictions = [
            {"ml_available": True, "ml_label": 0, "ml_score": 0.1},
            {"ml_available": True, "ml_label": 1, "ml_score": 0.9},
        ]
        with patch("app.pipeline.predict_importance", side_effect=predictions) as predict:
            [result] = enrich_with_ml([thread], "student")
        self.assertEqual(
            [call.args[0] for call in predict.call_args_list],
            [
                preprocess_for_model(message["subject"], message["text_plain"], message.get("text_html"))
                for message in original
            ],
        )
        self.assertEqual(predict.call_args_list[0].args[0], "subject семинар body сдать отчёты")
        self.assertEqual(result["ml_label"], 1)

    def test_threshold_and_calibration_follow_the_artifact(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            directory = root / "student"
            directory.mkdir()
            (directory / "model.json").write_text(json.dumps({
                "format": 1, "artifact_dir": "run-demo", "preprocess": PREPROCESS_VERSION,
                "threshold": 0.36, "calibrator_coef": 2.0, "calibrator_intercept": -0.5,
            }), encoding="utf-8")
            model = get_role_model_config("student", root)
            self.assertEqual((model.threshold, model.calib_a, model.calib_b), (0.36, 2.0, -0.5))
            self.assertEqual(model.fasttext_path, directory / "run-demo" / "fasttext.bin")

    def test_incomplete_llm_response_leaves_uncertain_mail_for_review(self):
        class IncompleteResponse:
            def generate(self, messages, json_object=False):
                return '{"items": [], "digest": ""}'

        result = triage_and_summarize(
            [{"uid": "1", "subject": "Пример"}], UserProfile(), IncompleteResponse(),
        )
        self.assertTrue(result["llm_fallback"])
        self.assertIsNone(result["items"][0]["is_important"])
        self.assertIn("проверить вручную", format_telegram_message(result, window_minutes=30, new_total=1))

    def test_important_email_with_empty_llm_digest_uses_model_fallback(self):
        class EmptyDigest:
            def generate(self, messages, json_object=False):
                return '{"items": [{"id": "1", "is_important": true}], "digest": ""}'

        result = triage_and_summarize(
            [{"uid": "1", "subject": "Срок сдачи", "ml_label": 1}],
            UserProfile(),
            EmptyDigest(),
        )
        self.assertTrue(result["llm_fallback"])
        self.assertIn("Срок сдачи", format_telegram_message(result, window_minutes=30, new_total=1))
