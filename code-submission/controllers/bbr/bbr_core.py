"""Pure Behaviour-Based Robotics logic for the CW2 T-maze.

Architecture (highest priority first):

1. AvoidObstacle   -- front proximity above a threshold
2. TurnAtJunction  -- short hard turn when the followed wall opens
3. FollowCorridor  -- centre between the left/right walls

The cue activates the right-turn option for TurnAtJunction; it does not
store the turn direction in a flag.

The cue does not set a ``turn_right`` flag.  It raises the activation of
the right-wall behaviour; the right-hand wall itself keeps that
activation alive while the robot travels to and around the junction.
"""

from __future__ import annotations

from dataclasses import dataclass

from cw2common import constants as C
from cw2common.perception import clip_wheel

DEFAULTS: dict[str, float] = {
    "base_speed": 1.5,
    "corridor_gain": 0.6,
    "corridor_deadband": 0.03,
    "steer_smoothing": 0.6,
    "wall_target": 0.10,
    "wall_gain": 4.0,
    "steer_limit": 1.2,
    "avoid_threshold": 0.45,
    "side_contact_threshold": 0.35,
    "avoid_speed": 0.5,
    "avoid_steer": 1.2,
    "marker_threshold": C.GS_BLACK_THRESHOLD,
    "marker_confirm_steps": float(C.MARKER_CONFIRM_STEPS),
    "right_activation_on": 0.8,
    "right_hold_threshold": 0.02,
    "right_decay_tau": 8.0,
    "opening_threshold": 0.05,
    "wall_recent_tau": 16.0,
    "wall_recent_min": 0.02,
    "junction_distance_m": 0.38,
    "turn_cooldown_m": 0.50,
    "turn_duration": 1.7,
    "turn_inner": 0.2,
    "turn_outer": 2.5,
}


@dataclass(frozen=True)
class BbrStep:
    v_left: float
    v_right: float
    behavior: str
    a_right: float
    marker_steps: int
    left_signal: float
    right_signal: float
    front_signal: float
    wall_recent: float
    turn_steps: int
    distance_m: float


def wall_signals(prox: list[float]) -> tuple[float, float, float]:
    """Return (left, right, front) wall signals from normalized ps0..ps7."""
    if len(prox) != 8:
        raise ValueError("expected 8 normalized proximity values")
    right = max(prox[0], prox[1], prox[2])
    left = max(prox[3], prox[4], prox[5])
    front = max(prox[6], prox[7])
    return left, right, front


class BbrCore:
    def __init__(self, params: dict[str, float] | None = None) -> None:
        self.params = {**DEFAULTS, **(params or {})}
        self.a_right = 0.0
        self.marker_steps = 0
        self.wall_recent = 0.0
        self.turn_steps = 0
        self.distance = 0.0
        self.next_turn_distance = 0.0
        self.last_corridor_steer = 0.0

    def reset(self) -> None:
        self.a_right = 0.0
        self.marker_steps = 0
        self.wall_recent = 0.0
        self.turn_steps = 0
        self.distance = 0.0
        self.next_turn_distance = 0.0
        self.last_corridor_steer = 0.0

    def _clip_steer(self, steer: float) -> float:
        limit = self.params["steer_limit"]
        return max(-limit, min(limit, steer))

    def step(
        self,
        ground_black: tuple[float, float, float],
        prox: list[float],
        dt: float = C.SIM_DT,
    ) -> BbrStep:
        marker = max(ground_black)
        if marker >= self.params["marker_threshold"]:
            self.marker_steps += 1
        else:
            self.marker_steps = 0
        if self.marker_steps >= int(self.params["marker_confirm_steps"]):
            self.a_right = max(self.a_right, self.params["right_activation_on"])

        left, right, front = wall_signals(prox)

        # Bistable behaviour activation: the marker starts it, the right
        # wall sustains it.  Without the marker the right wall alone never
        # pushes the activation above 0.5.
        if self.a_right > 0.5 and right >= self.params["right_hold_threshold"]:
            self.a_right = min(
                1.0, self.a_right + dt / self.params["right_decay_tau"] * 0.5
            )
        else:
            self.a_right = max(0.0, self.a_right - dt / self.params["right_decay_tau"])

        selected_wall = right if self.a_right >= 0.5 else left
        self.wall_recent = max(
            selected_wall, self.wall_recent - dt / self.params["wall_recent_tau"]
        )
        if (
            self.turn_steps == 0
            and front <= self.params["avoid_threshold"]
            and max(left, right) <= self.params["side_contact_threshold"]
            and selected_wall < self.params["opening_threshold"]
            and self.wall_recent > self.params["wall_recent_min"]
            and self.distance >= self.params["junction_distance_m"]
            and self.distance >= self.next_turn_distance
        ):
            self.turn_steps = int(round(self.params["turn_duration"] / dt))
            self.wall_recent = 0.0
            self.next_turn_distance = self.distance + self.params["turn_cooldown_m"]

        base = self.params["base_speed"]
        if (
            front > self.params["avoid_threshold"]
            or max(left, right) > self.params["side_contact_threshold"]
        ):
            behavior = "avoid"
            self.last_corridor_steer = 0.0
            direction = 1.0 if left > right else -1.0
            v_left = self.params["avoid_speed"] + direction * self.params["avoid_steer"]
            v_right = self.params["avoid_speed"] - direction * self.params["avoid_steer"]
        elif self.turn_steps > 0:
            self.turn_steps -= 1
            self.last_corridor_steer = 0.0
            if self.a_right >= 0.5:
                behavior = "turn_right"
                v_left = self.params["turn_outer"]
                v_right = self.params["turn_inner"]
            else:
                behavior = "turn_left"
                v_left = self.params["turn_inner"]
                v_right = self.params["turn_outer"]
        else:
            behavior = "follow_corridor"
            difference = left - right
            if abs(difference) < self.params["corridor_deadband"]:
                difference = 0.0
            raw_steer = self._clip_steer(self.params["corridor_gain"] * difference)
            smoothing = self.params["steer_smoothing"]
            steer = smoothing * self.last_corridor_steer + (1.0 - smoothing) * raw_steer
            self.last_corridor_steer = steer
            v_left = base + steer
            v_right = base - steer

        v_left = clip_wheel(v_left)
        v_right = clip_wheel(v_right)
        speed_m_s = 0.5 * (v_left + v_right) * C.WHEEL_RADIUS_M
        self.distance += abs(speed_m_s) * dt

        return BbrStep(
            v_left=v_left,
            v_right=v_right,
            behavior=behavior,
            a_right=self.a_right,
            marker_steps=self.marker_steps,
            left_signal=left,
            right_signal=right,
            front_signal=front,
            wall_recent=self.wall_recent,
            turn_steps=self.turn_steps,
            distance_m=self.distance,
        )
