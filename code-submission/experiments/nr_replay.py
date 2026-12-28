"""Offline replay for Task 3.D: feed the recorded closed-loop sensors to the
same NR v1 SNN, without letting the replay motor output change the input.

The replay uses the fixed ``controller.csv`` sensory sequence from a run;
the SNN's computed wheel commands are recorded but never applied to the
simulation.  This isolates the neural computation and lets us compare the
replay's neural/motor traces with the closed-loop ``nr.csv``.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cw2common import constants as C
from cw2common.logging_utils import read_csv, write_json
from cw2common.perception import black_strength, normalized_proximity
from cw2common.protocol import RunConfig, build_trials
from controllers.nr.nr_core import A, F, J, M, TL, TR, NrCore

TRACE_INDEX = (M, J, TL, TR, F, A)
TRACE_NAME = ("M", "J", "TL", "TR", "F", "A")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    results = ROOT / "results" / args.run_id
    config = RunConfig.from_json(results / "config.json")
    params = dict(config.params)
    gs_white = params.get("gs_white", C.GS_WHITE_DEFAULT)
    gs_black = params.get("gs_black", C.GS_BLACK_DEFAULT)
    maze_by_trial = {
        trial.trial_id: trial.maze.value for trial in build_trials(config)
    }

    core = NrCore(params)
    ctrl = read_csv(results / "controller.csv")
    closed = read_csv(results / "nr.csv")
    ctrl_by = defaultdict(list)
    closed_by = defaultdict(list)
    for row in ctrl:
        ctrl_by[int(row["trial_id"])].append(row)
    for row in closed:
        closed_by[int(row["trial_id"])].append(row)

    if args.out:
        out_dir = Path(args.out)
    else:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out_dir = results / f"replay_{stamp}"
    out_dir.mkdir(parents=True, exist_ok=True)
    rows: list[list[object]] = []
    per_trial: dict[str, dict[str, object]] = {}
    per_maze: dict[str, dict[str, float]] = {}

    for trial_id in sorted(ctrl_by):
        core.reset()
        max_dv = 0.0
        max_dtrace = 0.0
        n = 0
        for c_row, n_row in zip(ctrl_by[trial_id], closed_by[trial_id]):
            reset = int(n_row["reset"])
            if reset:
                core.reset()
                vl = vr = 0.0
                traces = [0.0] * len(TRACE_INDEX)
            else:
                ground = tuple(
                    black_strength(float(c_row[f"gs{i}"]), gs_white, gs_black)
                    for i in range(3)
                )
                prox = [
                    normalized_proximity(float(c_row[f"ps{i}"]))
                    for i in range(8)
                ]
                step = core.step(ground, prox)
                vl, vr = step.v_left, step.v_right
                traces = [step.trace[index] for index in TRACE_INDEX]
            closed_vl = float(n_row["v_left"])
            closed_vr = float(n_row["v_right"])
            dv = max(abs(vl - closed_vl), abs(vr - closed_vr))
            dtrace = max(
                abs(traces[k] - float(n_row[f"tr_{TRACE_NAME[k]}"]))
                for k in range(len(TRACE_INDEX))
            )
            max_dv = max(max_dv, dv)
            max_dtrace = max(max_dtrace, dtrace)
            trace_pairs = []
            for k in range(len(TRACE_INDEX)):
                trace_pairs.extend(
                    [
                        round(traces[k], 6),
                        round(float(n_row[f"tr_{TRACE_NAME[k]}"]), 6),
                    ]
                )
            rows.append(
                [
                    trial_id,
                    maze_by_trial.get(trial_id, "?"),
                    int(n_row["step"]),
                    round(vl, 6),
                    round(vr, 6),
                    round(closed_vl, 6),
                    round(closed_vr, 6),
                    round(dv, 9),
                    round(dtrace, 9),
                    *trace_pairs,
                ]
            )
            n += 1
        maze = str(maze_by_trial.get(trial_id, "?"))
        per_trial[str(trial_id)] = {
            "maze": maze,
            "n": n,
            "max_abs_diff_v": max_dv,
            "max_abs_diff_trace": max_dtrace,
        }
        agg = per_maze.setdefault(
            maze, {"trials": 0, "max_abs_diff_v": 0.0, "max_abs_diff_trace": 0.0}
        )
        agg["trials"] += 1
        agg["max_abs_diff_v"] = max(agg["max_abs_diff_v"], max_dv)
        agg["max_abs_diff_trace"] = max(agg["max_abs_diff_trace"], max_dtrace)

    header = (
        "trial_id",
        "maze",
        "step",
        "replay_v_left",
        "replay_v_right",
        "closed_v_left",
        "closed_v_right",
        "abs_diff_v",
        "abs_diff_trace",
        *[
            name
            for trace_name in TRACE_NAME
            for name in (f"replay_tr_{trace_name}", f"closed_tr_{trace_name}")
        ],
    )
    with (out_dir / "replay.csv").open("w", newline="", encoding="utf-8") as handle:
        import csv as _csv

        writer = _csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)

    summary = {
        "run_id": args.run_id,
        "method": "fixed recorded sensors; replay motor never fed back",
        "per_maze": per_maze,
        "per_trial": per_trial,
        "overall": {
            "max_abs_diff_v": max(
                (item["max_abs_diff_v"] for item in per_trial.values()), default=0.0
            ),
            "max_abs_diff_trace": max(
                (item["max_abs_diff_trace"] for item in per_trial.values()),
                default=0.0,
            ),
        },
    }
    write_json(out_dir / "replay_summary.json", summary)
    print(
        f"replay {args.run_id}: "
        f"max|dv|={summary['overall']['max_abs_diff_v']:.3e}, "
        f"max|dtrace|={summary['overall']['max_abs_diff_trace']:.3e}"
    )
    print(f"wrote {out_dir}")


if __name__ == "__main__":
    main()
