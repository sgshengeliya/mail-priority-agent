from __future__ import annotations

import argparse
import json
import time
from datetime import datetime

from app.config import WORKER_SLEEP_SECONDS
from app.db import init_db
from app.logging_summary import summarize_run
from app.multiuser_pipeline import process_all_users_once


def main() -> int:
    ap = argparse.ArgumentParser(description="Multi-user Summary Agent worker")
    ap.add_argument("--once", action="store_true", help="Один проход по всем активным пользователям")
    ap.add_argument("--loop", action="store_true", help="Бесконечный цикл обработки")
    ap.add_argument("--no-send", action="store_true", help="Не отправлять сообщения в Telegram, только вывести результат")
    args = ap.parse_args()

    init_db()

    def run_once() -> None:
        results = process_all_users_once(send=not args.no_send)
        safe_results = [summarize_run(result) for result in results]
        print(json.dumps({"ts": datetime.now().isoformat(), "results": safe_results}, ensure_ascii=False))

    if args.once or not args.loop:
        run_once()
        return 0

    print(f"Worker loop started. Sleep: {WORKER_SLEEP_SECONDS} sec. Press Ctrl+C to stop.")
    while True:
        try:
            run_once()
        except Exception as exc:
            print(datetime.now().isoformat(), "ERROR", type(exc).__name__)
        time.sleep(WORKER_SLEEP_SECONDS)


if __name__ == "__main__":
    raise SystemExit(main())
