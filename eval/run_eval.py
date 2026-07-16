#!/usr/bin/env python
"""
Runs every registered scenario and writes CSV/markdown/chart reports to
`eval/reports/`.

Usage (from the repo root, with the backend's virtualenv active and a
reachable Postgres — this hits the real database, same as the pytest
suite):

    DJANGO_SETTINGS_MODULE=config.settings.test python eval/run_eval.py

Or simply: `pytest eval/ -m eval` for the pass/fail regression signal
without the report artifacts, or `pytest eval/ --eval-report` is NOT a
real pytest flag — always use this script for the full report.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.test")

import django  # noqa: E402

django.setup()

from django.test.runner import DiscoverRunner  # noqa: E402
from django.test.utils import setup_test_environment, teardown_test_environment  # noqa: E402

from eval.harness.report import generate_all_reports  # noqa: E402
from eval.harness.simulator import run_scenario  # noqa: E402
from eval.scenarios import ALL_SCENARIOS  # noqa: E402


def main() -> int:
    setup_test_environment()
    runner = DiscoverRunner()
    old_config = runner.setup_databases()

    try:
        results = []
        for scenario in ALL_SCENARIOS:
            print(f"Running: {scenario.id} ({scenario.language}) ...", end=" ")
            result = run_scenario(scenario)
            status = "OK" if result.success else "FAILED"
            turns, latency = result.turns_to_completion, result.total_latency_ms
            print(f"{status} — {turns} turns, {latency}ms simulated total")
            results.append(result)

        artifacts = generate_all_reports(results)
        print("\nReports written:")
        for kind, path in artifacts.items():
            print(f"  {kind}: {path if path else '(matplotlib not installed — skipped)'}")

        failures = [r for r in results if not r.success]
        if failures:
            print(f"\n{len(failures)} scenario(s) failed: {[r.scenario.id for r in failures]}")
            return 1
        return 0
    finally:
        runner.teardown_databases(old_config)
        teardown_test_environment()


if __name__ == "__main__":
    raise SystemExit(main())
