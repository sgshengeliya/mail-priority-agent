import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app import multiuser_pipeline as pipeline
from app import pipeline as single_user
from app.domain import UserProfile
from app.logging_summary import summarize_run


class MailReviewTest(unittest.TestCase):
    def test_logging_keeps_counts_and_omits_mail_and_response(self):
        run = {
            "status": "sent", "new_total": 1, "important_count": 1,
            "emails": [{"subject": "private text"}],
            "tg_text": "private digest",
            "triage": {"raw_llm_response": "private response", "llm_fallback": True},
            "chat_id": "private id", "llm_error": "private error",
        }
        self.assertEqual(summarize_run(run), {
            "status": "sent", "new_total": 1, "important_count": 1, "llm_fallback": True,
        })

    def test_dry_run_does_not_consume_mail_and_send_does(self):
        account = SimpleNamespace(
            is_configured=True, imap_host="example.org", imap_port=993,
            mail_login="demo", mail_password="demo", mailbox="INBOX", window_minutes=30,
        )
        message = {"uid": "7", "subject": "Demo"}
        user = {"id": 3, "telegram_chat_id": "demo"}
        with (
            patch.object(pipeline, "get_mail_account_for_user_id", return_value=account),
            patch.object(pipeline, "get_profile_for_user_id", return_value=UserProfile()),
            patch.object(pipeline, "fetch_recent_emails_for_account", return_value=[message]),
            patch.object(pipeline, "get_seen_uids", return_value=set()),
            patch.object(pipeline, "enrich_with_ml", side_effect=lambda threads, role: threads),
            patch.object(pipeline, "triage_and_summarize", return_value={
                "items": [{"id": "7", "is_important": True}],
                "digest": "demo digest",
            }) as triage,
            patch.object(pipeline, "send_message_to") as send,
            patch.object(pipeline, "mark_seen_uids") as mark_seen,
        ):
            self.assertEqual(pipeline.process_user_once(user, send=False)["status"], "ok")
            send.assert_not_called()
            mark_seen.assert_not_called()
            send.side_effect = RuntimeError("unavailable")
            with self.assertRaises(RuntimeError):
                pipeline.process_user_once(user, send=True)
            mark_seen.assert_not_called()
            send.side_effect = None
            self.assertEqual(pipeline.process_user_once(user, send=True)["status"], "sent")
            mark_seen.assert_called_once_with(3, ["7"])

            triage.return_value = {
                "items": [{"id": "7", "is_important": False}],
                "digest": "Новых важных писем нет.",
            }
            send.reset_mock()
            mark_seen.reset_mock()
            result = pipeline.process_user_once(user, send=True)
            self.assertEqual(result["status"], "ok")
            self.assertEqual(result["tg_text"], "")
            send.assert_not_called()
            mark_seen.assert_called_once_with(3, ["7"])

    def test_single_user_skips_empty_digest(self):
        state = {"seen_uids": []}
        with (
            patch.object(single_user, "validate_required"),
            patch.object(single_user, "load_state", return_value=state),
            patch.object(single_user, "fetch_recent_emails", return_value=[{"uid": "7"}]),
            patch.object(single_user, "process_email_batch", return_value={"status": "ok", "tg_text": ""}),
            patch.object(single_user, "DELIVERY_MODE", "telegram"),
            patch.object(single_user, "send_message") as send,
            patch.object(single_user, "save_state") as save,
        ):
            self.assertEqual(single_user.run_once()["status"], "ok")
            send.assert_not_called()
            save.assert_called_once_with(state)
            self.assertIn("7", state["seen_uids"])
