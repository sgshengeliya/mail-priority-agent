import json
from pathlib import Path

from .config import DEFAULT_ROLE, USER_PROFILE_PATH
from .domain import UserProfile


def load_user_profile(path: str | Path | None = None, role_override: str | None = None) -> UserProfile:
    p = Path(path) if path else USER_PROFILE_PATH
    data = {}
    if p.exists():
        data = json.loads(p.read_text(encoding="utf-8"))
    if role_override:
        data["role"] = role_override
    return UserProfile.from_dict(data, default_role=DEFAULT_ROLE)
