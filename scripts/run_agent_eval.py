"""Run the labelled 30-case agent evaluation.

Usage:
    .venv/bin/python scripts/run_agent_eval.py
    .venv/bin/python scripts/run_agent_eval.py --live

Deterministic fallback is the default. ``--live`` calls the configured LLM
provider explicitly and may spend credits.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.metrics import evaluate_agents


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the CatalogOps labelled agent evaluation.",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Call the configured LLM provider for each eval case",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Include per-case results in JSON output",
    )
    args = parser.parse_args(argv)

    result = evaluate_agents(live=args.live)
    if args.json:
        print(json.dumps(result, indent=2, default=str))
        return 0

    summary = {
        key: value
        for key, value in result.items()
        if key != "results"
    }
    print(json.dumps(summary, indent=2, default=str))
    failures = [row for row in result["results"] if not row["passed"]]
    if failures:
        print("\nMismatches:")
        for row in failures:
            print(
                f"- label {row['label_id']} {row['rule_id']}: "
                f"expected agent={row['expected_agent']} "
                f"actions={row['expected_actions']}; "
                f"got agent={row['actual_agent']} "
                f"actions={row['actual_actions']}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
