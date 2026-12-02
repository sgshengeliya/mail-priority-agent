from __future__ import annotations
import argparse, json, shutil, time, traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from dotenv import load_dotenv
from app.pipeline import process_email_batch
load_dotenv()

def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

def _safe_job_id_from_name(p: Path) -> str:
    name = p.stem
    return name[len("job_"):] if name.startswith("job_") else name

def _normalize_job_emails(emails: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized = []
    for m in emails:
        m2 = dict(m)
        if "text_plain" not in m2 and "body" in m2: m2["text_plain"] = m2.get("body") or ""
        if "text_html" not in m2: m2["text_html"] = ""
        normalized.append(m2)
    return normalized

def process_job(job_path: Path, out_dir: Path, profile_path: str | None = None, role_override: str | None = None) -> Path:
    job: dict[str, Any] = json.loads(job_path.read_text(encoding="utf-8"))
    job_id = str(job.get("job_id") or _safe_job_id_from_name(job_path))
    window_minutes = int(job.get("window_minutes") or 30)
    emails = _normalize_job_emails(list(job.get("emails") or []))
    processed_at = _utc_now_iso()
    try:
        result = process_email_batch(emails, window_minutes=window_minutes, role_override=role_override or job.get("role"), profile_path=profile_path or job.get("user_profile_path"))
        result.update({"job_id": job_id, "created_at": job.get("created_at"), "processed_at": processed_at, "llm_error": result.get("triage", {}).get("llm_error", "")})
    except Exception as e:
        result = {"status": "error", "job_id": job_id, "created_at": job.get("created_at"), "processed_at": processed_at, "window_minutes": window_minutes, "new_total": len(emails), "important_count": 0, "important_ids": [], "emails": emails, "summary": "", "tg_text": f"Ошибка обработки job {job_id}: {type(e).__name__}: {e}", "llm_error": traceback.format_exc()}
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"result_{job_id}.json"; tmp_path = out_dir / f".tmp_result_{job_id}.json"
    tmp_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"); tmp_path.replace(out_path)
    return out_path

def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--jobs-dir", default=None); ap.add_argument("--once", action="store_true"); ap.add_argument("--sleep", type=int, default=1800); ap.add_argument("--role", choices=["student", "teacher"], default=None); ap.add_argument("--profile", default=None)
    args = ap.parse_args(); base = Path(__file__).resolve().parent; jobs_dir = Path(args.jobs_dir).expanduser() if args.jobs_dir else (base / "jobs")
    in_dir = jobs_dir / "in"; out_dir = jobs_dir / "out"; done_dir = jobs_dir / "done"; done_dir.mkdir(parents=True, exist_ok=True); (out_dir / "sent").mkdir(parents=True, exist_ok=True)
    def _pass_once() -> None:
        in_dir.mkdir(parents=True, exist_ok=True)
        job_files = sorted(in_dir.glob("job_*.json"), key=lambda p: p.stat().st_mtime)
        if not job_files: print(_utc_now_iso(), "No jobs"); return
        for jp in job_files:
            try:
                print(_utc_now_iso(), "Processing", jp.name); out_path = process_job(jp, out_dir, profile_path=args.profile, role_override=args.role); shutil.move(str(jp), str(done_dir / jp.name)); print(_utc_now_iso(), "OK ->", out_path.name)
            except Exception as e:
                try: shutil.move(str(jp), str(done_dir / (jp.name + ".error")))
                except Exception: pass
                print(_utc_now_iso(), "ERROR", jp.name, repr(e))
    if args.once: _pass_once(); return 0
    while True: _pass_once(); time.sleep(int(args.sleep))
if __name__ == "__main__":
    raise SystemExit(main())
