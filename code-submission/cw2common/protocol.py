"""Run configuration, trial construction and outcome definitions."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class Maze(str, Enum):
    A = "A"  # no mark: turn left
    B = "B"  # mark: turn right

    @property
    def side(self) -> str:
        return "left" if self is Maze.A else "right"


TERMINAL_OUTCOMES = ("success", "wrong_turn", "timeout", "stuck")


@dataclass(frozen=True)
class TrialSpec:
    trial_id: int
    maze: Maze
    seed: int


@dataclass(frozen=True)
class RunConfig:
    run_id: str
    controller: str
    world: str
    mazes: tuple[Maze, ...]
    trials_per_maze: int
    seed: int
    mode: str = "calibration"
    noise_sigma: float = 0.0
    notes: str = ""
    params: dict[str, float] = field(default_factory=dict)
    er: dict[str, Any] = field(default_factory=dict)
    marker_override: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RunConfig":
        mazes = tuple(Maze(item) for item in data["mazes"])
        if not mazes:
            raise ValueError("mazes must not be empty")
        if data["trials_per_maze"] < 1:
            raise ValueError("trials_per_maze must be >= 1")
        marker_override = data.get("marker_override")
        if marker_override is not None and marker_override not in ("A", "B"):
            raise ValueError("marker_override must be 'A', 'B' or null")
        return cls(
            run_id=str(data["run_id"]),
            controller=str(data["controller"]),
            world=str(data["world"]),
            mazes=mazes,
            trials_per_maze=int(data["trials_per_maze"]),
            seed=int(data["seed"]),
            mode=str(data.get("mode", "calibration")),
            noise_sigma=float(data.get("noise_sigma", 0.0)),
            notes=str(data.get("notes", "")),
            params={str(key): float(value) for key, value in data.get("params", {}).items()},
            er=dict(data.get("er", {})),
            marker_override=marker_override,
        )

    @classmethod
    def from_json(cls, path: Path) -> "RunConfig":
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))


def build_trials(config: RunConfig) -> list[TrialSpec]:
    """Interleave mazes so every trial index sees both sides."""
    trials: list[TrialSpec] = []
    trial_id = 1
    for index in range(config.trials_per_maze):
        for maze in config.mazes:
            trials.append(
                TrialSpec(trial_id=trial_id, maze=maze, seed=config.seed + trial_id)
            )
            trial_id += 1
    return trials


def outcome_counts(outcomes: list[str]) -> dict[str, int]:
    counts = {name: 0 for name in TERMINAL_OUTCOMES}
    for outcome in outcomes:
        if outcome not in counts:
            raise ValueError(f"unknown outcome: {outcome}")
        counts[outcome] += 1
    if sum(counts.values()) != len(outcomes):
        raise ValueError("outcomes do not sum to the number of trials")
    return counts
