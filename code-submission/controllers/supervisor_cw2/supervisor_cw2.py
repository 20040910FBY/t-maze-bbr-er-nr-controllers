"""CW2 supervisor: reset, run trials, record poses and terminal outcomes.

It reads the run configuration from ``CW2_RUN_CONFIG`` (set by
``experiments/run_webots.py``), writes ``meta.json`` and
``supervisor.csv`` under ``results/<run_id>/``, and quits the simulation
when all trials are finished.
"""

from __future__ import annotations

import json
import math
import os
import platform
import random
import statistics
import subprocess
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from controller import Supervisor

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from cw2common import constants as C
from cw2common.arena import PoseSample, path_efficiency, path_length, turn_angle_error_deg
from cw2common.er import ErConfig, ErGA
from cw2common.judge import terminal_outcome
from cw2common.logging_utils import (
    CsvWriter,
    ER_TRIAL_HEADER,
    SUPERVISOR_HEADER,
    write_json,
)
from cw2common.protocol import Maze, RunConfig, build_trials, outcome_counts


def load_config() -> RunConfig:
    config_path = os.environ.get("CW2_RUN_CONFIG")
    if not config_path:
        raise SystemExit(
            "CW2_RUN_CONFIG is not set; launch with experiments/run_webots.py "
            "or a config file."
        )
    return RunConfig.from_json(Path(config_path))


def git_commit(root: Path) -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return "unknown"


def webots_version() -> str:
    """Read the Webots version from WEBOTS_HOME when available.

    The world header is R2023b; no machine-specific path is required.
    """
    home = os.environ.get("WEBOTS_HOME")
    if home:
        try:
            return (Path(home) / "resources" / "version.txt").read_text(
                encoding="utf-8"
            ).strip()
        except OSError:
            pass
    return "R2023b"


class SupervisorRunner:
    def __init__(self) -> None:
        self.supervisor = Supervisor()
        self.robot = self.supervisor.getFromDef("Controller")
        self.mark = self.supervisor.getFromDef("Mark")
        if self.robot is None or self.mark is None:
            raise SystemExit("missing DEF Controller or DEF Mark")

        self.trans_field = self.robot.getField("translation")
        self.rot_field = self.robot.getField("rotation")
        self.mark_trans_field = self.mark.getField("translation")
        self.emitter = self.supervisor.getDevice("emitter")
        self.receiver = self.supervisor.getDevice("receiver")
        self.receiver.enable(C.TIME_STEP_MS)

        self.config = load_config()
        self.results = PROJECT_ROOT / "results" / self.config.run_id
        self.results.mkdir(parents=True, exist_ok=True)
        if (self.results / "summary.json").exists():
            raise SystemExit(f"run already completed: {self.results}")

        config_dict = asdict(self.config)
        config_dict["mazes"] = [maze.value for maze in self.config.mazes]
        self.meta = {
            "run_id": self.config.run_id,
            "commit": git_commit(PROJECT_ROOT),
            "config": config_dict,
            "machine": platform.node(),
            "platform": platform.platform(),
            "python": sys.version,
            "webots": webots_version(),
            "protocol_version": C.PROTOCOL_VERSION,
            "started_at": datetime.now(timezone.utc).isoformat(),
        }
        write_json(self.results / "meta.json", self.meta)
        self.log_steps = (
            True
            if self.config.mode != "evolve"
            else bool(self.config.er.get("log_steps", False))
        )
        self.csv = (
            CsvWriter(self.results / "supervisor.csv", SUPERVISOR_HEADER)
            if self.log_steps
            else None
        )
        self.summaries: list[dict[str, object]] = []
        self.er_trials: list[dict[str, object]] = []
        self.contact_messages: dict[int, tuple[int, int]] = {}
        self.next_trial_id = 1

    def send(self, message: str) -> None:
        self.emitter.send(message.encode("utf-8"))

    def set_marker(self, maze: Maze) -> None:
        position = C.MARK_VISIBLE if maze is Maze.B else C.MARK_HIDDEN
        self.mark_trans_field.setSFVec3f(list(position))
        self.mark.resetPhysics()

    def _start_rotation(self, trial) -> list[float]:
        jitter = float(self.config.params.get("start_yaw_jitter_deg", 0.0))
        if trial is None or jitter <= 0.0:
            return list(C.START_ROT)
        angle = math.radians(random.Random(trial.seed).uniform(-jitter, jitter))
        x, y, z, a = C.START_ROT
        norm = math.sqrt(x * x + y * y + z * z)
        x, y, z = x / norm, y / norm, z / norm
        c, s = math.cos(a), math.sin(a)
        one = 1.0 - c
        r0 = [
            [c + x * x * one, x * y * one - z * s, x * z * one + y * s],
            [y * x * one + z * s, c + y * y * one, y * z * one - x * s],
            [z * x * one - y * s, z * y * one + x * s, c + z * z * one],
        ]
        cy, sy = math.cos(angle), math.sin(angle)
        ry = [[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]]
        rot = [
            [sum(ry[i][k] * r0[k][j] for k in range(3)) for j in range(3)]
            for i in range(3)
        ]
        trace = rot[0][0] + rot[1][1] + rot[2][2]
        ang = math.acos(max(-1.0, min(1.0, (trace - 1.0) / 2.0)))
        if ang < 1e-8:
            return [1.0, 0.0, 0.0, 0.0]
        den = 2.0 * math.sin(ang)
        ax = (rot[2][1] - rot[1][2]) / den
        ay = (rot[0][2] - rot[2][0]) / den
        az = (rot[1][0] - rot[0][1]) / den
        axis_norm = math.sqrt(ax * ax + ay * ay + az * az)
        return [ax / axis_norm, ay / axis_norm, az / axis_norm, ang]

    def reset_robot(self, trial=None) -> None:
        self.trans_field.setSFVec3f(list(C.START_TRANS))
        self.rot_field.setSFRotation(self._start_rotation(trial))
        self.robot.resetPhysics()

    def run_trial(self, trial) -> dict[str, object]:
        marker_maze = (
            trial.maze
            if self.config.marker_override is None
            else Maze(self.config.marker_override)
        )
        self.set_marker(marker_maze)
        self.reset_robot(trial)
        self.send(f"TRIAL {trial.trial_id} {trial.maze.value} {trial.seed}")

        poses: list[PoseSample] = []
        outcome = None
        for step in range(C.TRIAL_STEPS):
            if self.supervisor.step(C.TIME_STEP_MS) == -1:
                raise SystemExit(0)
            position = self.robot.getPosition()
            rotation = self.rot_field.getSFRotation()
            poses.append(PoseSample(step, position[0], position[2]))
            self.csv.write(
                [
                    trial.trial_id,
                    step,
                    round(step * C.SIM_DT, 4),
                    round(position[0], 6),
                    round(position[1], 6),
                    round(position[2], 6),
                    round(rotation[0], 6),
                    round(rotation[1], 6),
                    round(rotation[2], 6),
                    round(rotation[3], 6),
                    trial.maze.value,
                    1 if trial.maze is Maze.B else 0,
                ]
            )
            result = terminal_outcome(poses, trial.maze.side)
            if result.outcome != "timeout":
                outcome = result
                if C.EARLY_STOP_ON_TERMINAL:
                    break

        if outcome is None:
            outcome = terminal_outcome(poses, trial.maze.side)

        actual_path = path_length(poses)
        turn_error = turn_angle_error_deg(poses, trial.maze.side)
        summary = {
            "trial_id": trial.trial_id,
            "maze": trial.maze.value,
            "seed": trial.seed,
            "outcome": outcome.outcome,
            "outcome_step": outcome.step,
            "completion_time_s": round(outcome.step * C.SIM_DT, 3)
            if outcome.outcome == "success"
            else None,
            "path_length_m": round(actual_path, 4),
            "path_efficiency": round(path_efficiency(actual_path), 4),
            "turn_angle_error_deg": None if turn_error is None else round(turn_error, 2),
            "n_steps": len(poses),
        }
        self.summaries.append(summary)
        print(
            f"TRIAL {trial.trial_id} maze={trial.maze.value} "
            f"outcome={outcome.outcome} step={outcome.step} "
            f"path={actual_path:.3f}m"
        )

        self.send(f"END {trial.trial_id}")
        for _ in range(2):
            if self.supervisor.step(C.TIME_STEP_MS) == -1:
                break
        return summary

    def read_messages(self) -> None:
        while self.receiver.getQueueLength() > 0:
            message = self.receiver.getString()
            self.receiver.nextPacket()
            parts = message.split()
            if parts and parts[0] == "CONTACT" and len(parts) >= 4:
                try:
                    self.contact_messages[int(parts[1])] = (
                        int(parts[2]),
                        int(parts[3]),
                    )
                except ValueError:
                    pass

    def send_genome(self, genome: list[float], hidden: int) -> None:
        weights = " ".join(f"{value:.6f}" for value in genome)
        self.send(f"GENOME {hidden} {weights}")

    def run_er_trial(
        self,
        genome: list[float],
        maze: Maze,
        generation: int,
        hidden: int,
    ) -> tuple[float, dict[str, object]]:
        trial_id = self.next_trial_id
        self.next_trial_id += 1
        self.set_marker(maze)
        self.reset_robot()
        self.send_genome(genome, hidden)
        self.send(f"TRIAL {trial_id} {maze.value} {self.config.seed + trial_id}")

        poses: list[PoseSample] = []
        outcome = None
        for step in range(C.TRIAL_STEPS):
            if self.supervisor.step(C.TIME_STEP_MS) == -1:
                raise SystemExit(0)
            position = self.robot.getPosition()
            rotation = self.rot_field.getSFRotation()
            poses.append(PoseSample(step, position[0], position[2]))
            if self.csv is not None:
                self.csv.write(
                    [
                        trial_id,
                        step,
                        round(step * C.SIM_DT, 4),
                        round(position[0], 6),
                        round(position[1], 6),
                        round(position[2], 6),
                        round(rotation[0], 6),
                        round(rotation[1], 6),
                        round(rotation[2], 6),
                        round(rotation[3], 6),
                        maze.value,
                        1 if maze is Maze.B else 0,
                    ]
                )
            self.read_messages()
            result = terminal_outcome(poses, maze.side)
            if result.outcome != "timeout":
                outcome = result
                break

        if outcome is None:
            outcome = terminal_outcome(poses, maze.side)
        self.send(f"END {trial_id}")
        for _ in range(3):
            if self.supervisor.step(C.TIME_STEP_MS) == -1:
                break
            self.read_messages()

        episodes, contact_steps = self.contact_messages.pop(trial_id, (0, 0))
        actual_path = path_length(poses)
        target = (-0.35, -0.16) if maze.side == "left" else (0.35, -0.16)
        initial_distance = math.hypot(
            C.START_TRANS[0] - target[0], C.START_TRANS[2] - target[1]
        )
        final_distance = (
            math.hypot(poses[-1].x - target[0], poses[-1].z - target[1])
            if poses
            else initial_distance
        )
        progress = max(0.0, (initial_distance - final_distance) / initial_distance) * 20.0
        if outcome.outcome == "success":
            score = 100.0 + 50.0 * (1.0 - outcome.step / C.TRIAL_STEPS)
        else:
            score = -50.0
        score += progress - 10.0 * episodes - 0.05 * contact_steps

        record = {
            "generation": generation,
            "trial_id": trial_id,
            "maze": maze.value,
            "outcome": outcome.outcome,
            "score": round(score, 4),
            "contact_episodes": episodes,
            "contact_steps": contact_steps,
            "completion_s": round(outcome.step * C.SIM_DT, 3)
            if outcome.outcome == "success"
            else None,
            "path_length_m": round(actual_path, 4),
            "path_efficiency": round(path_efficiency(actual_path), 4),
        }
        self.er_trials.append(record)
        self.er_csv.write(
            [
                generation,
                trial_id,
                maze.value,
                outcome.outcome,
                round(score, 4),
                episodes,
                contact_steps,
                record["completion_s"],
                record["path_length_m"],
                record["path_efficiency"],
            ]
        )
        return score, record

    def evaluate_genome(
        self, genome: list[float], generation: int, hidden: int
    ) -> float:
        scores = []
        for maze in (Maze.A, Maze.B):
            score, _ = self.run_er_trial(genome, maze, generation, hidden)
            scores.append(score)
        return sum(scores) / len(scores)

    def run_evolution(self) -> None:
        er_config = ErConfig.from_dict(self.config.er)
        ga = ErGA(er_config)
        self.er_csv = CsvWriter(self.results / "er_trials.csv", ER_TRIAL_HEADER)
        checkpoint = self.results / "er_checkpoint.pkl"
        history: list[dict[str, float]] = []
        start_generation = 0
        if bool(self.config.er.get("resume", False)) and checkpoint.exists():
            start_generation, history = ga.load_checkpoint(checkpoint)

        best_score = -1e9
        best_genome: list[float] | None = None
        best_generation = -1
        last_improvement = start_generation

        for generation in range(start_generation, er_config.generations):
            scored: list[tuple[list[float], float]] = []
            for genome in ga.population:
                score = self.evaluate_genome(genome, generation, er_config.hidden)
                scored.append((genome, score))

            best_genome_generation, best_score_generation = ga.best(scored)
            scores = [score for _, score in scored]
            mean_score = statistics.mean(scores)
            std_score = statistics.pstdev(scores)
            if best_score_generation > best_score:
                best_score = best_score_generation
                best_genome = best_genome_generation
                best_generation = generation
                last_improvement = generation
                write_json(
                    PROJECT_ROOT / "models" / "er_best.json",
                    {
                        "inputs": er_config.inputs,
                        "hidden": er_config.hidden,
                        "outputs": er_config.outputs,
                        "weights": best_genome,
                        "fitness": best_score,
                        "generation": best_generation,
                        "seed": er_config.seed,
                    },
                )
            history.append(
                {
                    "generation": generation,
                    "best": round(best_score_generation, 4),
                    "mean": round(mean_score, 4),
                    "std": round(std_score, 4),
                }
            )
            ga.save_checkpoint(checkpoint, generation, history)
            print(
                f"GEN {generation}: best={best_score_generation:.3f} "
                f"mean={mean_score:.3f} std={std_score:.3f}"
            )
            if generation - last_improvement >= er_config.stop_patience:
                print("stopping: fitness plateau")
                break
            if generation < er_config.generations - 1:
                ga.next_generation(scored)

        with CsvWriter(
            self.results / "fitness_history.csv",
            ("generation", "best", "mean", "std"),
        ) as writer:
            for item in history:
                writer.write(
                    [
                        item["generation"],
                        item["best"],
                        item["mean"],
                        item["std"],
                    ]
                )

        summary = {
            "run_id": self.config.run_id,
            "mode": "evolve",
            "commit": self.meta["commit"],
            "generations_completed": len(history),
            "best_fitness": best_score,
            "best_generation": best_generation,
            "best_genome_path": "models/er_best.json",
            "history": history,
            "n_trials": len(self.er_trials),
            "trials": self.er_trials,
            "config": self.meta["config"],
        }
        write_json(self.results / "summary.json", summary)
        self.er_csv.close()
        if self.csv is not None:
            self.csv.close()
        print(f"CW2 ER done: best={best_score:.3f} generations={len(history)}")
        self.supervisor.simulationQuit(0)

    def run_trials(self) -> None:
        trials = build_trials(self.config)
        print(f"CW2 supervisor: {len(trials)} trials, run_id={self.config.run_id}")
        for trial in trials:
            self.run_trial(trial)

        counts = outcome_counts([str(item["outcome"]) for item in self.summaries])
        summary = {
            "run_id": self.config.run_id,
            "commit": self.meta["commit"],
            "n": len(self.summaries),
            "counts": counts,
            "trials": self.summaries,
            "config": self.meta["config"],
        }
        write_json(self.results / "summary.json", summary)
        if self.csv is not None:
            self.csv.close()
        print(f"CW2 supervisor done: {json.dumps(counts)}")
        self.supervisor.simulationQuit(0)

    def run(self) -> None:
        if self.config.mode == "evolve":
            self.run_evolution()
        else:
            self.run_trials()


if __name__ == "__main__":
    SupervisorRunner().run()
