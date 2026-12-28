"""Launch Webots with a CW2 run configuration.

Examples:
    python experiments/run_webots.py --config experiments/configs/D0001_calibration.json --mode fast
    python experiments/run_webots.py --config experiments/configs/D0001_calibration.json --mode gui
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cw2common.webots_locator import find_webots

SAFE_RUN_ID = re.compile(r"^[A-Za-z0-9_.-]+$")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--mode", choices=("fast", "gui"), default="fast")
    parser.add_argument(
        "--wait",
        action="store_true",
        help="in GUI mode, wait until Webots is closed before returning",
    )
    parser.add_argument("--webots", default=None, help="path to the Webots executable")
    parser.add_argument("--run-id", default=None, help="override the run_id in the config")
    args = parser.parse_args()

    config_path = (ROOT / args.config).resolve()
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if args.run_id:
        config["run_id"] = args.run_id
    run_id = str(config["run_id"])
    if not SAFE_RUN_ID.match(run_id):
        raise SystemExit(f"unsafe run_id: {run_id!r}")

    world = (ROOT / str(config["world"])).resolve()
    if not world.exists():
        raise SystemExit(f"world not found: {world}")
    world_text = world.read_text(encoding="utf-8")
    if f'controller "{config["controller"]}"' not in world_text:
        raise SystemExit(
            f"world {world} does not contain controller {config['controller']!r}; "
            "check the config/world pair."
        )

    results = ROOT / "results" / run_id
    if (results / "summary.json").exists():
        raise SystemExit(f"run already completed: {results}")
    results.mkdir(parents=True, exist_ok=True)
    (results / "config.json").write_text(
        json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    try:
        exe = find_webots(args.webots, ROOT, write_cache=True)
    except FileNotFoundError as exc:
        raise SystemExit(str(exc))
    if not exe.exists():
        raise SystemExit(f"Webots executable not found: {exe}")

    env = os.environ.copy()
    env["CW2_RUN_CONFIG"] = str(results / "config.json")
    env["CW2_RUN_ID"] = run_id
    env["CW2_ROOT"] = str(ROOT)

    command = [str(exe)]
    if args.mode == "fast":
        command += ["--batch", "--mode=fast", "--no-rendering", "--stdout", "--stderr"]
    command.append(str(world))

    is_training = str(config.get("mode", "")) == "evolve"
    model_path = ROOT / "models" / "er_best.json"
    model_backup: Path | None = None
    if is_training and model_path.exists():
        model_backup = results / "er_best.before.json"
        shutil.copy2(model_path, model_backup)
        print(f"backed up ER model to: {model_backup}")

    print("launching:", " ".join(command))
    print("run_id:", run_id)
    if args.mode == "fast":
        with (results / "console.log").open("w", encoding="utf-8") as out, (
            results / "console.err.log"
        ).open("w", encoding="utf-8") as err:
            completed = subprocess.run(command, cwd=ROOT, env=env, stdout=out, stderr=err)
        print(f"Webots exit code: {completed.returncode}")
        if is_training and model_backup is not None and completed.returncode != 0:
            shutil.copy2(model_backup, model_path)
            print("ER training failed; restored the original model.")
        elif is_training and model_backup is not None:
            print(f"ER training finished; new model kept; backup: {model_backup}")
    elif args.wait:
        print("GUI launched. Press Play, wait for all trials, then close Webots.")
        completed = subprocess.run(command, cwd=ROOT, env=env)
        print(f"Webots exit code: {completed.returncode}")
        if is_training and model_backup is not None and completed.returncode != 0:
            shutil.copy2(model_backup, model_path)
            print("ER training failed; restored the original model.")
        elif is_training and model_backup is not None:
            print(f"ER training finished; new model kept; backup: {model_backup}")
    else:
        subprocess.Popen(command, cwd=ROOT, env=env)
        print(
            "GUI launched. Run the simulation; close Webots when finished. "
            "Use --wait if the next command must run after you close Webots."
        )
        if is_training and model_backup is not None:
            print(f"ER training may overwrite the model; backup: {model_backup}")


if __name__ == "__main__":
    main()
