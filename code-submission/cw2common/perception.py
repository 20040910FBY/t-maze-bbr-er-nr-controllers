"""Sensor normalisation and actuator clipping.

The ground range and black/white values are placeholders until the M1
calibration run; every function takes the measured values as arguments.
"""

from __future__ import annotations

from . import constants as C


def clip01(value: float) -> float:
    return 0.0 if value < 0.0 else 1.0 if value > 1.0 else value


def normalize(raw: float, raw_min: float, raw_max: float) -> float:
    if raw_max <= raw_min:
        raise ValueError("raw_max must be greater than raw_min")
    return clip01((raw - raw_min) / (raw_max - raw_min))


def black_strength(raw: float, white: float, black: float) -> float:
    """Return 1 on the black mark and 0 on white floor (works either polarity)."""
    span = white - black
    if abs(span) < 1e-9:
        return 0.0
    return clip01((white - raw) / span)


def normalized_proximity(raw: float) -> float:
    return normalize(raw, 0.0, C.PROX_RAW_MAX)


def sensor_vector(
    ground_raw: tuple[float, float, float],
    proximity_raw: tuple[float, ...],
    white: float = C.GS_WHITE_DEFAULT,
    black: float = C.GS_BLACK_DEFAULT,
) -> list[float]:
    """11 inputs: 3 ground black-strength values + 8 normalized proximities."""
    if len(proximity_raw) != 8:
        raise ValueError("expected 8 proximity readings")
    return [
        black_strength(ground_raw[0], white, black),
        black_strength(ground_raw[1], white, black),
        black_strength(ground_raw[2], white, black),
        *[normalized_proximity(value) for value in proximity_raw],
    ]


def clip_wheel(velocity: float) -> float:
    return max(-C.V_MAX, min(C.V_MAX, velocity))
