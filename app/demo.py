import argparse
import csv
import json
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from .pipeline import process_email_batch

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class FixtureSummarizer:
    def generate(self, messages: list[dict], max_tokens=None, json_object=False) -> str:
        return (EXAMPLES / "demo_response.json").read_text(encoding="utf-8")


def write_synthetic_training_set(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["date", "subject", "text_plain", "is_important", "thread_id"])
        start = date(2025, 1, 1)
        for index in range(96):
            code = chr(97 + index // 26) + chr(97 + index % 26)
            day = start + timedelta(days=index)
            writer.writerow([
                day, f"Дедлайн по учебному заданию {code}",
                f"Работу {code} нужно сдать. Проверьте критерии, приложите отчёт и отправьте решение.",
                1, f"assignment-{code}",
            ])
            writer.writerow([
                day, f"Еженедельный дайджест {code}",
                f"В выпуске {code} собрали новости сообщества и список открытых мероприятий.",
                0, f"newsletter-{code}",
            ])


def main() -> None:
    parser = argparse.ArgumentParser(description="Офлайн-демо приоритизации писем")
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--models-dir", type=Path, help="использовать локально обученную роль student")
    options.add_argument("--write-training-csv", type=Path, help="сохранить вымышленные письма для пробного обучения")
    args = parser.parse_args()
    if args.write_training_csv:
        write_synthetic_training_set(args.write_training_csv)
        return

    example = json.loads((EXAMPLES / "demo_emails.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="mail-agent-demo-") as temporary:
        result = process_email_batch(
            example, role_override="student", profile_path=str(EXAMPLES / "demo_profile.json"),
            llm_client=FixtureSummarizer(), models_dir=args.models_dir or Path(temporary),
        )
        print(result["tg_text"])
        if args.models_dir:
            for mail in result["emails"]:
                if not mail["ml_available"]:
                    raise SystemExit("Обучите локальную модель student и передайте путь к каталогу моделей")
                print(f"ML · {mail['subject']} · вероятность {mail['ml_score']:.3f}")


if __name__ == "__main__":
    main()
