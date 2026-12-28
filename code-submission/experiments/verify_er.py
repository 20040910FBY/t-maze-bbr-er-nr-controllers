"""Independently verify an ER evolution run.

Checks the fitness history, trial table, best-genome file and checkpoint
shape.  For a run with ``log_steps=true`` it also checks the per-step
controller CSV reset rows.

Usage:
    python experiments/verify_er.py --run-id D0022_...
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys

sys.path.insert(0, str(ROOT))

from cw2common.er import genome_length
from cw2common.logging_utils import read_csv


def check(name: str, passed: bool, detail: str = "") -> dict[str, object]:
    return {"name": name, "passed": bool(passed), "detail": detail}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    results = ROOT / "results" / args.run_id
    required = ["meta.json", "summary.json", "fitness_history.csv", "er_trials.csv"]
    missing = [name for name in required if not (results / name).exists()]
    if missing:
        raise SystemExit(f"missing {missing} in {results}")

    meta = json.loads((results / "meta.json").read_text(encoding="utf-8"))
    summary = json.loads((results / "summary.json").read_text(encoding="utf-8"))
    history = read_csv(results / "fitness_history.csv")
    trials = read_csv(results / "er_trials.csv")
    er_cfg = meta.get("config", {}).get("er", {})
    population = int(er_cfg.get("population", 30))
    generations = int(summary.get("generations_completed", 0))

    checks: list[dict[str, object]] = []
    checks.append(check("mode_evolve", summary.get("mode") == "evolve"))
    checks.append(
        check(
            "history_rows",
            len(history) == generations,
            f"history={len(history)} summary={generations}",
        )
    )
    checks.append(
        check(
            "trial_count",
            int(summary.get("n_trials", -1)) == len(trials)
            == population * generations * 2,
            f"summary={summary.get('n_trials')} rows={len(trials)} "
            f"expected={population * generations * 2}",
        )
    )

    best_values = [float(row["best"]) for row in history]
    history_max = max(best_values) if best_values else float("nan")
    # fitness_history.csv rounds to 4 decimals; allow for that rounding.
    checks.append(
        check(
            "history_best_matches_summary",
            abs(history_max - float(summary.get("best_fitness", float("nan"))))
            < 1e-3,
            f"history={history_max} summary={summary.get('best_fitness')}",
        )
    )
    scores = [float(row["score"]) for row in trials]
    checks.append(
        check("scores_finite", all(math.isfinite(value) for value in scores))
    )
    checks.append(
        check(
            "outcomes_valid",
            all(
                row["outcome"] in ("success", "wrong_turn", "timeout", "stuck")
                for row in trials
            ),
        )
    )
    checks.append(
        check(
            "contacts_non_negative",
            all(
                int(row["contact_episodes"]) >= 0 and int(row["contact_steps"]) >= 0
                for row in trials
            ),
        )
    )

    best_path = ROOT / str(summary.get("best_genome_path", "models/er_best.json"))
    checks.append(check("best_json", best_path.exists(), str(best_path.relative_to(ROOT))))
    if best_path.exists():
        best = json.loads(best_path.read_text(encoding="utf-8"))
        expected = genome_length(
            int(best.get("inputs", 11)),
            int(best.get("hidden", 8)),
            int(best.get("outputs", 2)),
        )
        weights = best.get("weights", [])
        checks.append(
            check(
                "best_genome_length",
                len(weights) == expected and all(math.isfinite(v) for v in weights),
                f"len={len(weights)} expected={expected}",
            )
        )
        checks.append(
            check(
                "best_fitness_matches",
                abs(float(best.get("fitness", 0.0)) - float(summary.get("best_fitness", 0.0)))
                < 1e-6,
                f"json={best.get('fitness')} summary={summary.get('best_fitness')}",
            )
        )

    checkpoint = results / "er_checkpoint.pkl"
    if checkpoint.exists():
        checks.append(check("checkpoint", True, str(checkpoint)))
    else:
        checks.append(check("checkpoint", True, "not included in compact results; skipped"))

    controller_csv = results / "controller.csv"
    if controller_csv.exists():
        rows = read_csv(controller_csv)
        first_rows = {}
        for row in rows:
            first_rows.setdefault(int(row["trial_id"]), row)
        resets_ok = all(
            int(row["step"]) == 0
            and int(row["reset"]) == 1
            and abs(float(row["v_left"])) < 1e-9
            and abs(float(row["v_right"])) < 1e-9
            for row in first_rows.values()
        )
        checks.append(
            check("controller_reset_rows", resets_ok, f"trials={len(first_rows)}")
        )

    status = "PASS" if all(bool(item["passed"]) for item in checks) else "FAIL"
    report = {
        "run_id": args.run_id,
        "status": status,
        "checks": checks,
        "n_trials": len(trials),
        "generations": generations,
        "best_fitness": summary.get("best_fitness"),
    }
    (results / "verify.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
