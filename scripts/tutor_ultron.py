"""Antigravity IDE Master Tutor script: purges poisoned cache, seeds curriculum, and audits live ULTRON."""

from __future__ import annotations

from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from config.settings import get_settings
from core.api_server import UltronService


def main() -> int:
    settings = get_settings()
    svc = UltronService(
        settings=settings,
        start_wake_listener=False,
        seed_admin=True,
        start_warmup=False,
        start_screen_watcher=False,
    )
    try:
        profile = svc.memory_manager.get_profile()
        if (profile.operator_name or "").strip().lower() in {"", "operator"}:
            svc.memory_store.set_operator_name("Shannu")

        audit = svc.tutor_engine.run_mastery_audit(svc)
        print("=" * 64)
        print(f"ANTIGRAVITY MASTER TUTOR REPORT FOR ULTRON OS v7.0")
        print(f"Overall Score : {audit.score}/100  (Grade: {audit.grade})")
        print(f"Active Lessons: {audit.active_lessons} | Active Skills: {audit.active_skills}")
        print(f"Purged Stale  : {audit.sanitized_cache_entries} learned cache entries")
        print("-" * 64)
        for dom in audit.domains:
            print(f"[{dom.status.upper():15s}] {dom.name:34s} {dom.score:3d}/100")
            print(f"    {dom.details}")
        if audit.recommendations:
            print("-" * 64)
            print("Recommendations:")
            for rec in audit.recommendations:
                print(f"  * {rec}")
        print("=" * 64)
        return 0
    finally:
        svc.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
