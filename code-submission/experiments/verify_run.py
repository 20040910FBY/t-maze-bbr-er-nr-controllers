"""Independently verify a run from its raw CSVs.

This script deliberately re-implements the geometric outcome rules from
``cw2common.arena`` / ``cw2common.judge`` and compares them with the
supervisor's live labels.  A disagreement is a FAIL, so a bug in the
judge cannot silently validate its own data.

Usage:
    python experiments/verify_run.py --run-id D0001_...
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys

sys.path.insert(0, str(ROOT))

from cw2common import constants as C
from cw2common.arena import (
    PoseSample,
    path_efficiency,
    path_length,
    turn_angle_error_deg,
)
from cw2common.judge import (
    direction_reversals,
    stop_and_go_events,
    terminal_outcome,
    wall_hug_metrics,
    wheel_effort,
)
from cw2common.logging_utils import CONTROLLER_HEADER, SUPERVISOR_HEADER, read_csv
from cw2common.perception import normalized_proximity
from cw2common.protocol import Maze, outcome_counts


def check(name: str, passed: bool, detail: str = "") -> dict[str, object]:
    return {"name": name, "passed": bool(passed), "detail": detail}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()

    results = ROOT / "results" / args.run_id
    meta_path = results / "meta.json"
    summary_path = results / "summary.json"
    sup_path = results / "supervisor.csv"
    ctrl_path = results / "controller.csv"
    if not all(path.exists() for path in (meta_path, summary_path, sup_path, ctrl_path)):
        raise SystemExit(f"missing files in {results}")

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    sup = read_csv(sup_path)
    ctrl = read_csv(ctrl_path)

    checks: list[dict[str, object]] = []
    checks.append(check("supervisor_rows", bool(sup), f"{len(sup)} rows"))
    checks.append(check("controller_rows", bool(ctrl), f"{len(ctrl)} rows"))
    checks.append(
        check(
            "supervisor_header",
            set(SUPERVISOR_HEADER).issubset(sup[0].keys()) if sup else False,
        )
    )
    checks.append(
        check(
            "controller_header",
            set(CONTROLLER_HEADER).issubset(ctrl[0].keys()) if ctrl else False,
        )
    )
    checks.append(check("summary_n", summary.get("n") == len(summary.get("trials", []))))

    verified_trials: list[dict[str, object]] = []
    for trial in summary.get("trials", []):
        trial_id = int(trial["trial_id"])
        maze = Maze(str(trial["maze"]))
        side = maze.side
        sup_rows = [row for row in sup if int(row["trial_id"]) == trial_id]
        ctrl_rows = [row for row in ctrl if int(row["trial_id"]) == trial_id]
        if not sup_rows or not ctrl_rows:
            checks.append(check(f"trial{trial_id}_rows", False, "missing rows"))
            continue

        poses = [
            PoseSample(int(row["step"]), float(row["x"]), float(row["z"]))
            for row in sup_rows
        ]
        recomputed = terminal_outcome(poses, side)
        checks.append(
            check(
                f"trial{trial_id}_outcome",
                recomputed.outcome == trial["outcome"]
                and recomputed.step == int(trial["outcome_step"]),
                f"live={trial['outcome']}@{trial['outcome_step']} "
                f"recomputed={recomputed.outcome}@{recomputed.step}",
            )
        )

        first = ctrl_rows[0]
        checks.append(
            check(
                f"trial{trial_id}_reset",
                int(first["step"]) == 0
                and int(first["reset"]) == 1
                and abs(float(first["v_left"])) < 1e-9
                and abs(float(first["v_right"])) < 1e-9,
                f"step={first['step']} reset={first['reset']} "
                f"v=({first['v_left']},{first['v_right']})",
            )
        )
        checks.append(
            check(
                f"trial{trial_id}_row_delta",
                abs(len(sup_rows) - len(ctrl_rows)) <= 2,
                f"supervisor={len(sup_rows)} controller={len(ctrl_rows)}",
            )
        )

        prox_values = []
        wheel_speeds = []
        differences = []
        finite = True
        in_range = True
        for row in ctrl_rows:
            ground = [float(row[name]) for name in ("gs0", "gs1", "gs2")]
            prox_raw = [float(row[f"ps{i}"]) for i in range(8)]
            left = float(row["v_left"])
            right = float(row["v_right"])
            values = ground + prox_raw + [left, right]
            finite = finite and all(math.isfinite(value) for value in values)
            in_range = in_range and all(0.0 <= value <= 4095.0 for value in prox_raw)
            in_range = in_range and all(0.0 <= value <= 4095.0 for value in ground)
            prox_values.append(max(normalized_proximity(value) for value in prox_raw))
            wheel_speeds.append(abs(left) + abs(right))
            differences.append(left - right)

        checks.append(check(f"trial{trial_id}_finite", finite))
        checks.append(check(f"trial{trial_id}_raw_range", in_range))
        checks.append(
            check(
                f"trial{trial_id}_speed_bound",
                max(wheel_speeds, default=0.0) <= 2 * C.V_MAX + 1e-6,
                f"max_sum={max(wheel_speeds, default=0.0):.3f}",
            )
        )

        wall = wall_hug_metrics(prox_values, wheel_speeds)
        actual_path = path_length(poses)
        turn_error = turn_angle_error_deg(poses, side)
        verified_trials.append(
            {
                "trial_id": trial_id,
                "maze": maze.value,
                "outcome": recomputed.outcome,
                "outcome_step": recomputed.step,
                "samples": len(poses),
                "path_length_m": round(actual_path, 4),
                "path_efficiency": round(path_efficiency(actual_path), 4),
                "turn_angle_error_deg": None if turn_error is None else round(turn_error, 2),
                "wheel_effort": round(wheel_effort([(float(r["v_left"]), float(r["v_right"])) for r in ctrl_rows]), 4),
                "direction_reversals": direction_reversals(differences),
                "stop_and_go_events": stop_and_go_events(wheel_speeds),
                **wall,
            }
        )

    counts = outcome_counts([str(item["outcome"]) for item in verified_trials])
    checks.append(
        check(
            "outcome_counts",
            counts == summary.get("counts"),
            f"recomputed={counts} summary={summary.get('counts')}",
        )
    )
    status = "PASS" if all(bool(item["passed"]) for item in checks) else "FAIL"
    report = {
        "run_id": args.run_id,
        "status": status,
        "commit": meta.get("commit"),
        "checks": checks,
        "trials": verified_trials,
    }
    (results / "verify.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps({"run_id": args.run_id, "status": status, "checks": checks}, indent=2))


if __name__ == "__main__":
    main()
