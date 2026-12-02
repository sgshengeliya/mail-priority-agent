import os
from pathlib import Path


def _load_env_file(path: str | None = None) -> None:
    if path is None:
        base = Path(__file__).resolve().parents[1]
        path = str(base / ".env")
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env_file()

BASE_DIR = Path(__file__).resolve().parents[1]
RUN_MODE = os.getenv("RUN_MODE", "once")
WINDOW_MINUTES = int(os.getenv("WINDOW_MINUTES", "30"))
TAIL_UIDS_TO_CHECK = int(os.getenv("TAIL_UIDS_TO_CHECK", "250"))
STATE_PATH = Path(os.getenv("STATE_PATH", str(BASE_DIR / "state.json")))
DELIVERY_MODE = os.getenv("DELIVERY_MODE", "telegram")
OUTBOX_DIR = Path(os.getenv("OUTBOX_DIR", str(BASE_DIR / "outbox")))
USER_PROFILE_PATH = Path(os.getenv("USER_PROFILE_PATH", str(BASE_DIR / "config" / "user_profile.json")))
DEFAULT_ROLE = os.getenv("USER_ROLE", "student").strip().lower()

IMAP_HOST = os.getenv("IMAP_HOST", "imap.yandex.ru")
IMAP_PORT = int(os.getenv("IMAP_PORT", "993"))
MAIL_LOGIN = os.getenv("MAIL_LOGIN")
MAIL_PASSWORD = os.getenv("MAIL_PASSWORD")
MAILBOX = os.getenv("MAILBOX", "INBOX")

TG_BOT_TOKEN = os.getenv("TG_BOT_TOKEN")
TG_CHAT_ID = os.getenv("TG_CHAT_ID")

MODELS_DIR = Path(os.getenv("MODELS_DIR", str(BASE_DIR / "models")))
IMPORTANT_THRESHOLD_STUDENT = float(os.getenv("IMPORTANT_THRESHOLD_STUDENT", os.getenv("IMPORTANT_THRESHOLD", "0.505")))
IMPORTANT_THRESHOLD_TEACHER = float(os.getenv("IMPORTANT_THRESHOLD_TEACHER", os.getenv("IMPORTANT_THRESHOLD", "0.505")))
CALIB_A_STUDENT = float(os.getenv("CALIB_A_STUDENT", "6.9543863999053865"))
CALIB_B_STUDENT = float(os.getenv("CALIB_B_STUDENT", "-3.9006695433483074"))
CALIB_A_TEACHER = float(os.getenv("CALIB_A_TEACHER", os.getenv("CALIB_A_STUDENT", "6.9543863999053865")))
CALIB_B_TEACHER = float(os.getenv("CALIB_B_TEACHER", os.getenv("CALIB_B_STUDENT", "-3.9006695433483074")))
ALLOW_MISSING_ROLE_MODELS = os.getenv("ALLOW_MISSING_ROLE_MODELS", "1") == "1"

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "local").strip().lower()
QWEN_PATH = Path(os.getenv("QWEN_PATH", str(MODELS_DIR / "Qwen3-8B")))
LLM_MAX_NEW_TOKENS = int(os.getenv("LLM_MAX_NEW_TOKENS", "1800"))
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.0"))

YANDEX_API_KEY = os.getenv("YANDEX_API_KEY") or os.getenv("YC_API_KEY")
YANDEX_IAM_TOKEN = os.getenv("YANDEX_IAM_TOKEN") or os.getenv("YC_IAM_TOKEN")
YANDEX_FOLDER_ID = os.getenv("YANDEX_FOLDER_ID") or os.getenv("YC_FOLDER_ID")
YANDEX_MODEL_URI = os.getenv("YANDEX_MODEL_URI")
YANDEX_COMPLETION_URL = os.getenv("YANDEX_COMPLETION_URL", "https://llm.api.cloud.yandex.net/foundationModels/v1/completion")


def yandex_model_uri() -> str | None:
    if YANDEX_MODEL_URI:
        return YANDEX_MODEL_URI
    if YANDEX_FOLDER_ID:
        return f"gpt://{YANDEX_FOLDER_ID}/yandexgpt-5-lite"
    return None


def validate_required(require_imap: bool = True) -> None:
    missing: list[str] = []
    if require_imap:
        for key, val in [("MAIL_LOGIN", MAIL_LOGIN), ("MAIL_PASSWORD", MAIL_PASSWORD)]:
            if not val:
                missing.append(key)
    if DELIVERY_MODE == "telegram":
        for key, val in [("TG_BOT_TOKEN", TG_BOT_TOKEN), ("TG_CHAT_ID", TG_CHAT_ID)]:
            if not val:
                missing.append(key)
    if LLM_PROVIDER == "yandex":
        if not (YANDEX_API_KEY or YANDEX_IAM_TOKEN):
            missing.append("YANDEX_API_KEY или YANDEX_IAM_TOKEN")
        if not yandex_model_uri():
            missing.append("YANDEX_FOLDER_ID или YANDEX_MODEL_URI")
    if missing:
        raise RuntimeError("Не заданы переменные окружения: " + ", ".join(missing))

# Multi-user mode
DATABASE_PATH = Path(os.getenv("DATABASE_PATH", str(BASE_DIR / "data" / "summary_agent.sqlite3")))
FERNET_KEY = os.getenv("FERNET_KEY") or os.getenv("SUMMARY_AGENT_FERNET_KEY")
BOT_POLL_TIMEOUT = int(os.getenv("BOT_POLL_TIMEOUT", "50"))
TELEGRAM_TIMEOUT = int(os.getenv("TELEGRAM_TIMEOUT", "60"))
WORKER_SLEEP_SECONDS = int(os.getenv("WORKER_SLEEP_SECONDS", str(max(60, WINDOW_MINUTES * 60))))
