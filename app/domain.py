from dataclasses import dataclass, field
from typing import Any, Literal

Role = Literal["student", "teacher"]


@dataclass
class UserProfile:
    role: Role = "student"
    custom_importance_rules: str = ""
    important_examples: list[str] = field(default_factory=list)
    not_important_examples: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None, default_role: str = "student") -> "UserProfile":
        data = data or {}
        role = str(data.get("role") or default_role or "student").strip().lower()
        if role not in {"student", "teacher"}:
            raise ValueError("role должен быть 'student' или 'teacher'")

        def _list(name: str) -> list[str]:
            val = data.get(name, [])
            if val is None:
                return []
            if isinstance(val, str):
                return [val] if val.strip() else []
            return [str(x).strip() for x in val if str(x).strip()]

        return cls(
            role=role,  # type: ignore[arg-type]
            custom_importance_rules=str(data.get("custom_importance_rules") or "").strip(),
            important_examples=_list("important_examples"),
            not_important_examples=_list("not_important_examples"),
        )
