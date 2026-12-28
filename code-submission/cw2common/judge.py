"""Terminal outcomes and event metrics for one T-maze trial.

The judge works on pose/proximity/wheel traces only; it never imports a
Webots module, so the verifier can recompute everything from CSV.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from . import constants as C
from .arena import PoseSample, in_reward_zone, in_wrong_arm


@dataclass(frozen=True)
class TrialOutcome:
    outcome: str
    step: int
    success_step: int | None = None
    wrong_step: int | None = None


def terminal_outcome(
    poses: list[PoseSample],
    side: str,
    total_steps: int = C.TRIAL_STEPS,
) -> TrialOutcome:
    """Return exactly one terminal outcome: success, wrong_turn, stuck or timeout."""
    for pose in poses:
        if in_reward_zone(pose.x, pose.z, side):
            return TrialOutcome("success", pose.step, success_step=pose.step)
        if in_wrong_arm(pose.x, pose.z, side):
            return TrialOutcome("wrong_turn", pose.step, wrong_step=pose.step)

    first = int(round(2.0 / C.SIM_DT))
    for index in range(first, len(poses) - C.STUCK_TERMINAL_STEPS):
        a = poses[index]
        b = poses[index + C.STUCK_TERMINAL_STEPS]
        if math.hypot(b.x - a.x, b.z - a.z) < C.STUCK_TERMINAL_EPS_M:
            return TrialOutcome("stuck", b.step)

    return TrialOutcome("timeout", total_steps)


def collision_episodes(contact_flags: list[bool]) -> list[tuple[int, int]]:
    """Hysteresis episodes: on after 3 contact steps, off after 3 clear steps."""
    episodes: list[tuple[int, int]] = []
    active = False
    on_count = 0
    off_count = 0
    start = 0
    for index, flag in enumerate(contact_flags):
        if not active:
            on_count = on_count + 1 if flag else 0
            if on_count >= C.CONTACT_CONFIRM_STEPS:
                active = True
                start = index - C.CONTACT_CONFIRM_STEPS + 1
                off_count = 0
        else:
            off_count = off_count + 1 if not flag else 0
            if off_count >= C.CONTACT_CONFIRM_STEPS:
                episodes.append((start, index - off_count))
                active = False
                on_count = 0
                off_count = 0
    if active:
        episodes.append((start, len(contact_flags) - 1))
    return episodes


def _first_clear_run(values: list[float], start: int, run: int) -> int | None:
    for index in range(start, len(values) - run + 1):
        if all(value < C.CONTACT_OFF for value in values[index : index + run]):
            return index
    return None


def wall_hug_metrics(
    proximity_max: list[float],
    wheel_speed_sum: list[float],
) -> dict[str, float | int | list[float]]:
    """Wall-hug and recovery metrics for one trial."""
    episodes = collision_episodes([value > C.CONTACT_ON for value in proximity_max])
    durations: list[float] = []
    recoveries: list[float] = []
    stuck_events = 0
    for start, end in episodes:
        clear = _first_clear_run(proximity_max, start, C.WALL_HUG_CLEAR_STEPS)
        durations.append(
            ((len(proximity_max) - start) if clear is None else (clear - start)) * C.SIM_DT
        )
        recovery = _first_clear_run(proximity_max, start, C.RECOVERY_CLEAR_STEPS)
        recoveries.append(
            ((len(proximity_max) - start) if recovery is None else (recovery - start)) * C.SIM_DT
        )
        for index in range(start, end + 1):
            if (
                index + C.STUCK_STEPS <= end
                and all(
                    speed < C.STUCK_SPEED_SUM
                    for speed in wheel_speed_sum[index : index + C.STUCK_STEPS]
                )
            ):
                stuck_events += 1
                break

    contact_steps = sum(value > C.CONTACT_ON for value in proximity_max)
    return {
        "collision_episodes": len(episodes),
        "wall_hug_durations_s": durations,
        "max_wall_hug_s": max(durations, default=0.0),
        "contact_fraction": contact_steps / len(proximity_max) if proximity_max else 0.0,
        "recovery_times_s": recoveries,
        "max_recovery_s": max(recoveries, default=0.0),
        "stuck_events": stuck_events,
    }


def wheel_effort(velocities: list[tuple[float, float]]) -> float:
    return sum((abs(left) + abs(right)) * C.SIM_DT for left, right in velocities)


def direction_reversals(difference: list[float]) -> int:
    signs = [1 if value > 0 else -1 if value < 0 else 0 for value in difference]
    signs = [sign for sign in signs if sign != 0]
    return sum(1 for a, b in zip(signs, signs[1:]) if a != b)


def stop_and_go_events(
    wheel_speed_sum: list[float],
    ignore_start_steps: int = int(round(1.0 / C.SIM_DT)),
    ignore_end_steps: int = int(round(1.0 / C.SIM_DT)),
) -> int:
    if len(wheel_speed_sum) <= ignore_start_steps + ignore_end_steps:
        return 0
    values = wheel_speed_sum[ignore_start_steps : len(wheel_speed_sum) - ignore_end_steps]
    events = 0
    run = 0
    for value in values:
        if value < 2.0 * 0.01 / C.WHEEL_RADIUS_M:
            run += 1
            if run == C.STUCK_STEPS:
                events += 1
        else:
            run = 0
    return events
