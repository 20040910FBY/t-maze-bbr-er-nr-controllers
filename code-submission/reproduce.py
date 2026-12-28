#!/usr/bin/env python3
"""One-command reproduction helper for the F21RO CW2 submission.

The submitted ``results/`` directory is the record of the final runs.
This script adds a simple, cross-platform way to (a) check that the
folder is complete and portable, (b) run a short smoke test, and
(c) re-run the submitted evaluation configs under new run ids.

Commands
--------
    python reproduce.py list
    python reproduce.py check
    python reproduce.py quick
    python reproduce.py run --group bbr
    python reproduce.py run --group er
    python reproduce.py run --group nr
    python reproduce.py run --group task4
    python reproduce.py run --group all
    python reproduce.py run --group all --include-training
    python reproduce.py run --group all --dry-run
    python reproduce.py clean

Only the Python standard library is used.  Webots is launched through
``experiments/run_webots.py``; no machine-specific path is stored here.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

# Never leave __pycache__ inside the submission folder.
sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent
CONFIG_DIR = ROOT / "experiments" / "configs"
RESULTS_DIR = ROOT / "results"
REPORTS_DIR = ROOT / "repro_reports"

EXPECTED_MODEL_SHA = "1b4fda42c46dfdf700e8723e0bfb4a58d033014b9edc469aa4aefce8551e03df"
EXPECTED_WEIGHTS = 112
EXPECTED_FITNESS = 118.97704211375736

WEBOTS_VERSION_RE = re.compile(r"R20\d{2}[a-z]?", re.IGNORECASE)
WINDOWS_DRIVE_RE = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]:[\\/](?![\\/])")

SKIP_DIRS = {"results", "repro_reports", "__pycache__", ".git"}
TEXT_SUFFIXES = {".py", ".json", ".wbt", ".sh", ".ps1", ".bat", ".cmd"}
FORBIDDEN_IMPORTS = {
    "tensorflow",
    "torch",
    "huggingface",
    "transformers",
    "keras",
    "jax",
    "flax",
    "matplotlib",
}
ALLOWED_EXTRA_IMPORTS = {"controller", "numpy", "sklearn", "__future__"}


def utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def rel(path: Path) -> str:
    return path.resolve().relative_to(ROOT).as_posix()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def local_roots() -> set[str]:
    names: set[str] = set()
    for entry in ROOT.iterdir():
        if entry.is_dir() and (entry / "__init__.py").exists():
            names.add(entry.name)
        if entry.is_file() and entry.suffix == ".py":
            names.add(entry.stem)
    return names


def load_runs() -> list[dict]:
    runs: list[dict] = []
    for config_path in sorted(CONFIG_DIR.glob("*.json")):
        config = read_json(config_path)
        run_id = str(config.get("run_id", config_path.stem))
        summary_path = RESULTS_DIR / run_id / "summary.json"
        summary = read_json(summary_path) if summary_path.exists() else None
        mode = str(config.get("mode", ""))
        if summary is not None and summary.get("mode") == "evolve":
            mode = "evolve"
        if mode == "evolve":
            group = "training"
        elif "_t4_" in run_id:
            group = "task4"
        else:
            group = str(config.get("controller", "unknown"))
        expected: dict | None = None
        if summary is not None:
            if summary.get("mode") == "evolve":
                expected = {
                    "kind": "evolve",
                    "generations": summary.get("generations_completed"),
                    "best_fitness": summary.get("best_fitness"),
                    "n_trials": summary.get("n_trials"),
                }
            else:
                expected = {
                    "kind": "trials",
                    "n": summary.get("n"),
                    "counts": summary.get("counts"),
                }
        runs.append(
            {
                "run_id": run_id,
                "config_path": config_path,
                "config": rel(config_path),
                "controller": config.get("controller"),
                "world": config.get("world"),
                "mode": mode,
                "group": group,
                "seed": config.get("seed"),
                "expected": expected,
            }
        )
    return runs


def expected_text(run: dict) -> str:
    expected = run.get("expected")
    if not expected:
        return "missing original results"
    if expected["kind"] == "evolve":
        return (
            f"gen={expected['generations']} "
            f"best={expected['best_fitness']} "
            f"trials={expected['n_trials']}"
        )
    counts = expected.get("counts") or {}
    parts = " ".join(f"{key}={counts[key]}" for key in sorted(counts))
    return f"n={expected['n']} {parts}"


def add_check(checks: list[dict], name: str, passed: bool, detail: str = "") -> None:
    checks.append({"name": name, "passed": bool(passed), "detail": detail})


def scan_absolute_paths() -> list[str]:
    failures: list[str] = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        parts = path.relative_to(ROOT).parts
        if any(part in SKIP_DIRS for part in parts):
            continue
        if path.resolve() == (ROOT / "reproduce.py").resolve():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for match in WINDOWS_DRIVE_RE.finditer(text):
            failures.append(f"{rel(path)}: {match.group(0)}")
        for needle in ("/Users/", "/home/", "file://"):
            if needle in text:
                failures.append(f"{rel(path)}: {needle}")
    return failures


def scan_imports() -> list[str]:
    stdlib = set(getattr(sys, "stdlib_module_names", ()))
    if not stdlib:
        return ["python<3.10: sys.stdlib_module_names unavailable; import scan skipped"]
    allowed = stdlib | ALLOWED_EXTRA_IMPORTS | local_roots()
    failures: list[str] = []
    for path in ROOT.rglob("*.py"):
        parts = path.relative_to(ROOT).parts
        if any(part in SKIP_DIRS for part in parts):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    if root in FORBIDDEN_IMPORTS:
                        if root == "matplotlib" and path.name.startswith("plot_"):
                            continue
                        failures.append(f"{rel(path)}:{node.lineno}: {alias.name}")
                    elif root not in allowed:
                        failures.append(f"{rel(path)}:{node.lineno}: {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    continue
                if node.module:
                    root = node.module.split(".")[0]
                    if root in FORBIDDEN_IMPORTS:
                        if root == "matplotlib" and path.name.startswith("plot_"):
                            continue
                        failures.append(f"{rel(path)}:{node.lineno}: {node.module}")
                    elif root not in allowed:
                        failures.append(f"{rel(path)}:{node.lineno}: {node.module}")
    return failures


def find_webots_or_fail(cli_path: str | None) -> Path:
    sys.path.insert(0, str(ROOT))
    from cw2common.webots_locator import find_webots

    # First-run convenience: remember the executable so quick/run do not
    # need the same discovery or an environment variable again.
    return find_webots(cli_path, ROOT, write_cache=True)


def find_webots_python() -> tuple[Path | None, str]:
    """Find the Python command Webots will use for the controllers.

    Webots R2023b does not bundle Python.  Unless Preferences names an
    explicit interpreter, it launches controllers with ``python`` (Windows)
    or ``python3`` (Linux/macOS).  This check verifies that such a command
    is actually on PATH and can report its version.
    """
    for name in ("python", "python3"):
        path = shutil.which(name)
        if not path:
            continue
        try:
            completed = subprocess.run(
                [path, "--version"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        version = (completed.stdout or completed.stderr).strip()
        if completed.returncode == 0 and version:
            return Path(path), version
    return None, ""


def webots_version(exe: Path) -> str:
    completed = subprocess.run(
        [str(exe), "--version"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    text = (completed.stdout or "") + "\n" + (completed.stderr or "")
    return text.strip()


def cmd_list(_args: argparse.Namespace) -> int:
    runs = load_runs()
    print(f"{'run_id':58} {'group':8} {'seed':10} expected")
    print("-" * 110)
    for run in runs:
        print(
            f"{run['run_id']:58} {run['group']:8} "
            f"{str(run['seed']):10} {expected_text(run)}"
        )
    print(f"\n{len(runs)} configs; {sum(1 for r in runs if r['group'] != 'training')} evaluation runs + "
          f"{sum(1 for r in runs if r['group'] == 'training')} training run.")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    checks: list[dict] = []
    add_check(checks, "python_version", sys.version_info >= (3, 10), platform.python_version())
    webots_python, webots_python_version = find_webots_python()
    add_check(
        checks,
        "webots_python",
        webots_python is not None,
        (
            f"{webots_python} ({webots_python_version})"
            if webots_python is not None
            else "python/python3 not on PATH; Webots controllers need one"
        ),
    )

    required = [
        "README.md",
        "CREDITS.md",
        "PROVENANCE.md",
        "requirements.txt",
        "reproduce.py",
        "controllers/bbr/bbr.py",
        "controllers/er/er.py",
        "controllers/nr/nr.py",
        "controllers/supervisor_cw2/supervisor_cw2.py",
        "cw2common/arena.py",
        "cw2common/constants.py",
        "cw2common/er.py",
        "cw2common/judge.py",
        "cw2common/lif.py",
        "cw2common/logging_utils.py",
        "cw2common/perception.py",
        "cw2common/protocol.py",
        "cw2common/webots_locator.py",
        "worlds/t_maze_bbr.wbt",
        "worlds/t_maze_er.wbt",
        "worlds/t_maze_nr.wbt",
        "worlds/ground.png",
        "models/er_best.json",
        "experiments/run_webots.py",
        "experiments/find_webots.py",
        "experiments/verify_run.py",
        "experiments/verify_er.py",
        "experiments/nr_replay.py",
        "protos/E-puck.proto",
        "protos/RectangleArena.proto",
    ]
    missing = [item for item in required if not (ROOT / item).exists()]
    add_check(checks, "required_files", not missing, "missing: " + ", ".join(missing) if missing else "all present")

    model_path = ROOT / "models" / "er_best.json"
    if model_path.exists():
        model = read_json(model_path)
        weights = model.get("weights", [])
        add_check(checks, "model_sha256", sha256(model_path) == EXPECTED_MODEL_SHA, sha256(model_path))
        add_check(checks, "model_weights", len(weights) == EXPECTED_WEIGHTS, f"{len(weights)} weights")
        add_check(
            checks,
            "model_fitness",
            abs(float(model.get("fitness", 0.0)) - EXPECTED_FITNESS) < 1e-6,
            f"fitness={model.get('fitness')} generation={model.get('generation')}",
        )
    else:
        add_check(checks, "model_sha256", False, "models/er_best.json missing")

    worlds = {
        "t_maze_bbr.wbt": "bbr",
        "t_maze_er.wbt": "er",
        "t_maze_nr.wbt": "nr",
    }
    for filename, controller in worlds.items():
        path = ROOT / "worlds" / filename
        if not path.exists():
            add_check(checks, f"world_{filename}", False, "missing")
            continue
        text = path.read_text(encoding="utf-8")
        add_check(
            checks,
            f"world_{filename}_controller",
            f'controller "{controller}"' in text,
            f"expected controller {controller}",
        )
        add_check(
            checks,
            f"world_{filename}_supervisor",
            'controller "supervisor_cw2"' in text,
            "expected supervisor_cw2",
        )
        add_check(checks, f"world_{filename}_no_gps", "GPS {" not in text, "no GPS node")

    runs = load_runs()
    add_check(checks, "configs_found", bool(runs), f"{len(runs)} configs")
    ids_ok = all(run["run_id"] == run["config_path"].stem for run in runs)
    add_check(checks, "configs_run_ids_match_filenames", ids_ok, "config filename stem == run_id")
    worlds_ok = all((ROOT / str(run["world"])).is_file() for run in runs)
    add_check(checks, "configs_worlds_exist", worlds_ok, "all config worlds exist")
    relative_ok = all(not Path(str(run["world"])).is_absolute() for run in runs)
    add_check(checks, "configs_worlds_relative", relative_ok, "no absolute world path")
    results_ok = all(run["expected"] is not None for run in runs)
    add_check(checks, "configs_have_original_results", results_ok, "results/<run_id>/summary.json present")
    seeds_ok = all(run["seed"] is not None for run in runs)
    add_check(checks, "configs_have_seeds", seeds_ok, "all configs have seed")

    path_failures = scan_absolute_paths()
    add_check(
        checks,
        "absolute_paths",
        not path_failures,
        "clean" if not path_failures else "; ".join(path_failures[:10]),
    )
    import_failures = scan_imports()
    add_check(
        checks,
        "allowed_imports",
        not import_failures,
        "clean" if not import_failures else "; ".join(import_failures[:10]),
    )

    if args.skip_webots:
        add_check(checks, "webots", True, "skipped (--skip-webots)")
    else:
        try:
            exe = find_webots_or_fail(args.webots)
            add_check(checks, "webots_executable", True, str(exe))
            version_text = webots_version(exe)
            match = WEBOTS_VERSION_RE.search(version_text)
            version = match.group(0) if match else "unknown"
            version_ok = version.lower() == "r2023b" or args.allow_other_version
            add_check(
                checks,
                "webots_version",
                version_ok,
                f"found {version}; required R2023b" + ("" if version_ok else " (use --allow-other-version to override)"),
            )
        except Exception as exc:  # noqa: BLE001 - report the actual failure
            add_check(checks, "webots", False, str(exc))

    print("\nF21RO CW2 submission check")
    print("=" * 78)
    for item in checks:
        status = "PASS" if item["passed"] else "FAIL"
        detail = f"  {item['detail']}" if item["detail"] else ""
        print(f"[{status}] {item['name']}{detail}")
    passed = all(item["passed"] for item in checks)
    print("=" * 78)
    print(f"RESULT: {'PASS' if passed else 'FAIL'} ({sum(1 for c in checks if c['passed'])}/{len(checks)} checks)")
    return 0 if passed else 1


def verify_command(run_id: str, mode: str) -> list[str]:
    script = "experiments/verify_er.py" if mode == "evolve" else "experiments/verify_run.py"
    return [sys.executable, script, "--run-id", run_id]


def run_command(config: str, run_id: str, mode: str, webots: str | None, sim_mode: str) -> list[str]:
    command = [
        sys.executable,
        "experiments/run_webots.py",
        "--config",
        config,
        "--run-id",
        run_id,
        "--mode",
        sim_mode,
    ]
    if sim_mode == "gui":
        # The launcher must wait until the user closes Webots; otherwise the
        # following verify command would run before the trials finish.
        command.append("--wait")
    if webots:
        command += ["--webots", webots]
    return command


def run_process(command: list[str]) -> int:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    print("+ " + " ".join(command))
    return subprocess.run(command, cwd=ROOT, env=env, check=False).returncode


def compare_result(run: dict, new_summary: dict) -> tuple[bool, str]:
    expected = run.get("expected") or {}
    if expected.get("kind") == "evolve":
        checks = [
            new_summary.get("generations_completed") == expected.get("generations"),
            new_summary.get("n_trials") == expected.get("n_trials"),
            abs(float(new_summary.get("best_fitness", 0.0)) - float(expected.get("best_fitness", 0.0))) < 1e-3,
        ]
        detail = (
            f"expected gen={expected.get('generations')} best={expected.get('best_fitness')} "
            f"trials={expected.get('n_trials')}; got gen={new_summary.get('generations_completed')} "
            f"best={new_summary.get('best_fitness')} trials={new_summary.get('n_trials')}"
        )
        return all(checks), detail
    expected_n = expected.get("n")
    expected_counts = expected.get("counts") or {}
    actual_counts = new_summary.get("counts") or {}
    ok = new_summary.get("n") == expected_n and actual_counts == expected_counts
    detail = f"expected n={expected_n} {expected_counts}; got n={new_summary.get('n')} {actual_counts}"
    return ok, detail


def run_one(run: dict, args: argparse.Namespace, stamp: str) -> dict:
    run_id = f"REPRO_{run['run_id']}_{stamp}"
    result = {
        "original_run_id": run["run_id"],
        "new_run_id": run_id,
        "config": run["config"],
        "group": run["group"],
        "expected": run.get("expected"),
        "status": "FAIL",
    }
    if args.dry_run:
        result["status"] = "DRY_RUN"
        result["commands"] = [
            run_command(run["config"], run_id, run["mode"], args.webots, args.mode),
            verify_command(run_id, run["mode"]),
        ]
        print(f"[dry-run] {run['run_id']} -> {run_id}")
        print("  run:    " + " ".join(result["commands"][0]))
        print("  verify: " + " ".join(result["commands"][1]))
        return result

    if run["mode"] == "evolve":
        model_path = ROOT / "models" / "er_best.json"
        with tempfile.TemporaryDirectory() as temp_dir:
            backup = Path(temp_dir) / "er_best.json"
            shutil.copy2(model_path, backup)
            try:
                code = run_process(run_command(run["config"], run_id, run["mode"], args.webots, args.mode))
                result["run_exit_code"] = code
                if code != 0:
                    return result
                verify_code = run_process(verify_command(run_id, run["mode"]))
                result["verify_exit_code"] = verify_code
                verify_path = RESULTS_DIR / run_id / "verify.json"
                if verify_path.exists():
                    verify = read_json(verify_path)
                    result["verify_status"] = verify.get("status")
                summary_path = RESULTS_DIR / run_id / "summary.json"
                if summary_path.exists():
                    summary = read_json(summary_path)
                    ok, detail = compare_result(run, summary)
                    result["compare_ok"] = ok
                    result["compare_detail"] = detail
                    result["trained_model_sha256"] = sha256(model_path)
                    result["status"] = "PASS" if (ok and result.get("verify_status") == "PASS") else "FAIL"
            finally:
                shutil.copy2(backup, model_path)
            result["model_restored"] = sha256(model_path) == EXPECTED_MODEL_SHA
        return result

    code = run_process(run_command(run["config"], run_id, run["mode"], args.webots, args.mode))
    result["run_exit_code"] = code
    if code != 0:
        return result
    verify_code = run_process(verify_command(run_id, run["mode"]))
    result["verify_exit_code"] = verify_code
    verify_path = RESULTS_DIR / run_id / "verify.json"
    if verify_path.exists():
        result["verify_status"] = read_json(verify_path).get("status")
    summary_path = RESULTS_DIR / run_id / "summary.json"
    if summary_path.exists():
        summary = read_json(summary_path)
        ok, detail = compare_result(run, summary)
        result["compare_ok"] = ok
        result["compare_detail"] = detail
        result["status"] = "PASS" if (ok and result.get("verify_status") == "PASS") else "FAIL"
    return result


def write_report(results: list[dict], stamp: str, groups: list[str]) -> None:
    out_dir = REPORTS_DIR / stamp
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "timestamp": stamp,
        "groups": groups,
        "results": results,
        "overall": "PASS" if all(item.get("status") == "PASS" for item in results) else "FAIL",
    }
    write_json(out_dir / "report.json", payload)
    lines = [
        f"# Reproduction report {stamp}",
        "",
        f"Groups: {', '.join(groups)}",
        "",
        "| original run | new run | status | verify | compare |",
        "|---|---|---|---|---|",
    ]
    for item in results:
        lines.append(
            f"| {item['original_run_id']} | {item['new_run_id']} | {item['status']} | "
            f"{item.get('verify_status', '-')} | {item.get('compare_detail', '-')} |"
        )
    lines += ["", f"Overall: **{payload['overall']}**", ""]
    (out_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"\nreport: {rel(out_dir / 'report.md')}")


def cmd_quick(args: argparse.Namespace) -> int:
    runs = load_runs()
    quick = next((run for run in runs if run["run_id"].startswith("D0030_")), None)
    if quick is None:
        print("D0030 config not found")
        return 1
    stamp = utc_stamp()
    result = run_one(quick, args, stamp)
    if args.dry_run:
        return 0
    print(f"\nquick status: {result['status']}")
    if result.get("compare_detail"):
        print(result["compare_detail"])
    return 0 if result["status"] == "PASS" else 1


def cmd_run(args: argparse.Namespace) -> int:
    runs = load_runs()
    selected: list[dict] = []
    for group in args.group:
        if group == "all":
            selected.extend(run for run in runs if run["group"] != "training")
        elif group == "task4":
            selected.extend(run for run in runs if "_t4_" in run["run_id"])
        else:
            selected.extend(run for run in runs if run["controller"] == group and run["group"] != "training")
    if args.include_training:
        selected.extend(run for run in runs if run["group"] == "training")
    # De-duplicate while keeping order.
    seen: set[str] = set()
    unique: list[dict] = []
    for run in selected:
        if run["run_id"] not in seen:
            seen.add(run["run_id"])
            unique.append(run)
    if not unique:
        print("no runs selected")
        return 1
    print(f"selected {len(unique)} runs: " + ", ".join(run["run_id"] for run in unique))
    stamp = utc_stamp()
    results: list[dict] = []
    for run in unique:
        result = run_one(run, args, stamp)
        results.append(result)
        if result["status"] != "PASS" and not args.keep_going and not args.dry_run:
            print(f"stopping after failure: {run['run_id']}")
            break
    if args.dry_run:
        return 0
    write_report(results, stamp, args.group)
    return 0 if all(item["status"] == "PASS" for item in results) else 1


def cmd_clean(args: argparse.Namespace) -> int:
    removed: list[str] = []
    for path in list(ROOT.rglob("__pycache__")):
        if path.is_dir():
            shutil.rmtree(path)
            removed.append(rel(path))
    for path in list(ROOT.rglob("*.pyc")):
        path.unlink()
        removed.append(rel(path))
    cache = ROOT / "webots_path.txt"
    if cache.exists():
        cache.unlink()
        removed.append("webots_path.txt")
    if args.all and REPORTS_DIR.exists():
        shutil.rmtree(REPORTS_DIR)
        removed.append("repro_reports/")
    if removed:
        print("removed:")
        for item in removed:
            print("  " + item)
    else:
        print("nothing to clean")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="F21RO CW2 reproduction helper")
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="list configs and expected results")
    p_list.set_defaults(func=cmd_list)

    p_check = sub.add_parser("check", help="preflight checks; does not run Webots")
    p_check.add_argument("--webots", default=None, help="path to the Webots executable")
    p_check.add_argument("--skip-webots", action="store_true", help="skip Webots discovery/version check")
    p_check.add_argument(
        "--allow-other-version",
        action="store_true",
        help="warn instead of failing when Webots is not R2023b",
    )
    p_check.set_defaults(func=cmd_check)

    p_quick = sub.add_parser("quick", help="run the 20-trial BBR smoke check")
    p_quick.add_argument("--webots", default=None)
    p_quick.add_argument("--mode", choices=("fast", "gui"), default="fast")
    p_quick.add_argument("--dry-run", action="store_true")
    p_quick.set_defaults(func=cmd_quick)

    p_run = sub.add_parser("run", help="re-run evaluation configs under new run ids")
    p_run.add_argument(
        "--group",
        action="append",
        choices=("bbr", "er", "nr", "task4", "all"),
        required=True,
        help="evaluation group; repeat for more than one",
    )
    p_run.add_argument("--include-training", action="store_true", help="also re-run D0037 ER training")
    p_run.add_argument("--webots", default=None)
    p_run.add_argument("--mode", choices=("fast", "gui"), default="fast")
    p_run.add_argument("--dry-run", action="store_true")
    p_run.add_argument("--keep-going", action="store_true", help="continue after a failed run")
    p_run.set_defaults(func=cmd_run)

    p_clean = sub.add_parser("clean", help="remove __pycache__, .pyc and webots_path.txt")
    p_clean.add_argument("--all", action="store_true", help="also remove repro_reports/")
    p_clean.set_defaults(func=cmd_clean)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
