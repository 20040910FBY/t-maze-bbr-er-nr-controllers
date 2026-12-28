"""Pure geometry helpers for the Lab 4 T-maze.

No Webots imports here so the module can be unit-tested without a
simulator.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from . import constants as C
from .protocol import Maze


@dataclass(frozen=True)
class PoseSample:
    step: int
    x: float
    z: float


def marker_translation(maze: Maze) -> tuple[float, float, float]:
    return C.MARK_VISIBLE if maze is Maze.B else C.MARK_HIDDEN


def in_reward_zone(x: float, z: float, side: str) -> bool:
    if not (C.REWARD_Z_LOW <= z <= C.REWARD_Z_HIGH):
        return False
    if side == "left":
        return x <= -C.REWARD_X_EDGE
    if side == "right":
        return x >= C.REWARD_X_EDGE
    raise ValueError(f"unknown side: {side}")


def in_wrong_arm(x: float, z: float, side: str) -> bool:
    if z > C.WRONG_ARM_Z:
        return False
    if side == "left":
        return x >= C.WRONG_ARM_X
    if side == "right":
        return x <= -C.WRONG_ARM_X
    raise ValueError(f"unknown side: {side}")


def path_length(poses: list[PoseSample]) -> float:
    return sum(
        math.hypot(b.x - a.x, b.z - a.z) for a, b in zip(poses, poses[1:])
    )


def path_efficiency(actual_m: float) -> float:
    if actual_m <= 1e-9:
        return 0.0
    return min(1.0, C.SHORTEST_PATH_M / actual_m)


def _heading_deg(poses: list[PoseSample], start: int, end: int) -> float | None:
    if end <= start:
        return None
    dx = poses[end].x - poses[start].x
    dz = poses[end].z - poses[start].z
    if math.hypot(dx, dz) < 1e-6:
        return None
    return math.degrees(math.atan2(dz, dx))


def turn_angle_error_deg(poses: list[PoseSample], side: str) -> float | None:
    """Compare the stem heading with the arm heading; target +/-90 degrees."""
    if len(poses) < 8:
        return None
    stem_end = next((i for i, p in enumerate(poses) if p.z <= C.JUNCTION_Z), None)
    # Measure the heading at arm entry (same x threshold as wrong-arm
    # detection), before wall-following oscillations further down the arm.
    arm_start = next(
        (i for i, p in enumerate(poses) if i > (stem_end or 0) and abs(p.x) >= 0.15),
        None,
    )
    if stem_end is None or arm_start is None or stem_end < 5:
        return None
    stem_heading = _heading_deg(poses, stem_end - 5, stem_end)
    arm_heading = _heading_deg(poses, arm_start - 5, arm_start)
    if stem_heading is None or arm_heading is None:
        return None
    expected = -90.0 if side == "left" else 90.0
    delta = (arm_heading - stem_heading + 180.0) % 360.0 - 180.0
    return abs((delta - expected + 180.0) % 360.0 - 180.0)
