import argparse, json
from app.config import RUN_MODE
from app.logging_summary import summarize_run
from app.pipeline import run_forever, run_once

def main() -> int:
    ap = argparse.ArgumentParser(description="Summary Agent: корпоративный почтовый агент")
    ap.add_argument("--role", choices=["student", "teacher"], default=None, help="Роль пользователя")
    ap.add_argument("--profile", default=None, help="Путь к user_profile.json")
    ap.add_argument("--once", action="store_true", help="Один проход независимо от RUN_MODE")
    args = ap.parse_args()
    if args.once or RUN_MODE == "once":
        result = run_once(role_override=args.role, profile_path=args.profile)
        print(json.dumps(summarize_run(result), ensure_ascii=False, indent=2))
    else:
        run_forever(role_override=args.role, profile_path=args.profile)
    return 0
if __name__ == "__main__":
    raise SystemExit(main())
