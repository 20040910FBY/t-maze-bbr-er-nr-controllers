"""Behaviour-Based Robotics controller for the CW2 T-maze.

The controller intentionally ignores the maze label in the TRIAL message;
all decisions come from the ground and proximity sensors.  Behaviour
selection is handled by ``BbrCore``: AvoidObstacle > TurnAtJunction >
FollowCorridor, with a persistent right-turn/wall behaviour activation.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from controller import Robot

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from cw2common import constants as C
from cw2common.logging_utils import (
    BBR_HEADER,
    CONTROLLER_HEADER,
    CsvWriter,
)
from cw2common.perception import black_strength, normalized_proximity
from cw2common.protocol import RunConfig
from controllers.bbr.bbr_core import BbrCore

RUN_ID = os.environ.get("CW2_RUN_ID", "unknown")
RESULT_DIR = PROJECT_ROOT / "results" / RUN_ID


class BbrController:
    def __init__(self) -> None:
        config_path = os.environ.get("CW2_RUN_CONFIG")
        self.config = (
            RunConfig.from_json(Path(config_path)) if config_path else None
        )
        params = dict(self.config.params) if self.config else {}
        self.gs_white = params.get("gs_white", C.GS_WHITE_DEFAULT)
        self.gs_black = params.get("gs_black", C.GS_BLACK_DEFAULT)
        self.core = BbrCore(params)

        self.robot = Robot()
        self.left = self.robot.getDevice("left wheel motor")
        self.right = self.robot.getDevice("right wheel motor")
        self.left.setPosition(float("inf"))
        self.right.setPosition(float("inf"))
        self.left.setVelocity(0.0)
        self.right.setVelocity(0.0)

        self.ground = [self.robot.getDevice(name) for name in C.GROUND_NAMES]
        for sensor in self.ground:
            sensor.enable(C.TIME_STEP_MS)
        self.prox = [self.robot.getDevice(name) for name in C.PROX_NAMES]
        for sensor in self.prox:
            sensor.enable(C.TIME_STEP_MS)

        self.receiver = self.robot.getDevice("receiver")
        self.receiver.enable(C.TIME_STEP_MS)

        self.controller_csv = CsvWriter(
            RESULT_DIR / "controller.csv", CONTROLLER_HEADER
        )
        self.bbr_csv = CsvWriter(RESULT_DIR / "bbr.csv", BBR_HEADER)
        self.trial_id = 0
        self.step = 0
        self.active = False
        self.reset_flag = False

    def handle_messages(self) -> None:
        while self.receiver.getQueueLength() > 0:
            message = self.receiver.getString()
            self.receiver.nextPacket()
            parts = message.split()
            if not parts:
                continue
            if parts[0] == "TRIAL" and len(parts) >= 4:
                # The maze label is intentionally not used for decisions.
                self.trial_id = int(parts[1])
                self.step = 0
                self.active = True
                self.reset_flag = True
                self.core.reset()
                self.left.setVelocity(0.0)
                self.right.setVelocity(0.0)
                print(f"BBR trial={self.trial_id}")
            elif parts[0] == "END":
                self.active = False
                self.left.setVelocity(0.0)
                self.right.setVelocity(0.0)

    def run(self) -> None:
        print("BBR_CONTROLLER_START")
        while self.robot.step(C.TIME_STEP_MS) != -1:
            self.handle_messages()
            ground_raw = [sensor.getValue() for sensor in self.ground]
            prox_raw = [sensor.getValue() for sensor in self.prox]
            if not self.active:
                continue

            ground_black = tuple(
                black_strength(value, self.gs_white, self.gs_black)
                for value in ground_raw
            )
            prox_norm = [normalized_proximity(value) for value in prox_raw]
            result = self.core.step(ground_black, prox_norm, C.SIM_DT)

            reset_row = self.reset_flag
            if reset_row:
                left = right = 0.0
                self.reset_flag = False
            else:
                left, right = result.v_left, result.v_right
            self.left.setVelocity(left)
            self.right.setVelocity(right)

            self.controller_csv.write(
                [
                    self.trial_id,
                    self.step,
                    round(self.step * C.SIM_DT, 4),
                    *[round(value, 3) for value in ground_raw],
                    *[round(value, 3) for value in prox_raw],
                    round(left, 4),
                    round(right, 4),
                    1 if reset_row else 0,
                ]
            )
            self.bbr_csv.write(
                [
                    self.trial_id,
                    self.step,
                    round(self.step * C.SIM_DT, 4),
                    round(result.a_right, 4),
                    result.marker_steps,
                    round(result.left_signal, 4),
                    round(result.right_signal, 4),
                    round(result.front_signal, 4),
                    result.behavior,
                    round(result.wall_recent, 4),
                    result.turn_steps,
                    round(result.distance_m, 4),
                    round(left, 4),
                    round(right, 4),
                    1 if reset_row else 0,
                ]
            )
            self.step += 1

        self.controller_csv.close()
        self.bbr_csv.close()


if __name__ == "__main__":
    BbrController().run()
