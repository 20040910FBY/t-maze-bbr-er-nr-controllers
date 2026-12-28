"""CSV/JSON logging with fixed schemas."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Sequence

SUPERVISOR_HEADER = (
    "trial_id",
    "step",
    "t",
    "x",
    "y",
    "z",
    "rx",
    "ry",
    "rz",
    "rw",
    "maze",
    "marker_visible",
)

ER_TRIAL_HEADER = (
    "generation",
    "trial_id",
    "maze",
    "outcome",
    "score",
    "contact_episodes",
    "contact_steps",
    "completion_s",
    "path_length_m",
    "path_efficiency",
)

ER_HEADER = (
    "trial_id",
    "step",
    "t",
    "out_left",
    "out_right",
    "contact",
    "reset",
)

BBR_HEADER = (
    "trial_id",
    "step",
    "t",
    "a_right",
    "marker_steps",
    "left_signal",
    "right_signal",
    "front_signal",
    "behavior",
    "wall_recent",
    "turn_steps",
    "distance_m",
    "v_left",
    "v_right",
    "reset",
)

NR_HEADER = (
    "trial_id",
    "step",
    "t",
    "v_M",
    "v_W",
    "v_J",
    "v_T",
    "v_TL",
    "v_TR",
    "v_F",
    "v_A",
    "spk_M",
    "spk_W",
    "spk_J",
    "spk_T",
    "spk_TL",
    "spk_TR",
    "spk_F",
    "spk_A",
    "tr_M",
    "tr_J",
    "tr_TL",
    "tr_TR",
    "tr_F",
    "tr_A",
    "v_left",
    "v_right",
    "reset",
)

CONTROLLER_HEADER = (
    "trial_id",
    "step",
    "t",
    "gs0",
    "gs1",
    "gs2",
    "ps0",
    "ps1",
    "ps2",
    "ps3",
    "ps4",
    "ps5",
    "ps6",
    "ps7",
    "v_left",
    "v_right",
    "reset",
)


class CsvWriter:
    def __init__(self, path: Path, header: Sequence[str]) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._file = path.open("w", newline="", encoding="utf-8")
        self._writer = csv.writer(self._file)
        self._writer.writerow(header)

    def write(self, row: Sequence[Any]) -> None:
        self._writer.writerow(row)
        self._file.flush()

    def close(self) -> None:
        self._file.flush()
        self._file.close()

    def __enter__(self) -> "CsvWriter":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))
