"""LIF spiking controller for the CW2 T-maze.

The controller ignores the maze label in TRIAL; all decisions come from
the ground and proximity sensors through ``NrCore``.  Neural membrane
potentials, spike counts and traces are logged per control step.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from controller import Robot

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from cw2common import constants as C
from cw2common.logging_utils import CONTROLLER_HEADER, NR_HEADER, CsvWriter
from cw2common.perception import black_strength, normalized_proximity
from cw2common.protocol import RunConfig
from controllers.nr.nr_core import A, F, J, M, N, T, TL, TR, W, NrCore

RUN_ID = os.environ.get("CW2_RUN_ID", "unknown")
RESULT_DIR = PROJECT_ROOT / "results" / RUN_ID


class NrController:
    def __init__(self) -> None:
        config_path = os.environ.get("CW2_RUN_CONFIG")
        self.config = (
            RunConfig.from_json(Path(config_path)) if config_path else None
        )
        params = dict(self.config.params) if self.config else {}
        self.gs_white = params.get("gs_white", C.GS_WHITE_DEFAULT)
        self.gs_black = params.get("gs_black", C.GS_BLACK_DEFAULT)
        self.core = NrCore(params)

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
        self.nr_csv = CsvWriter(RESULT_DIR / "nr.csv", NR_HEADER)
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
                print(f"NR trial={self.trial_id}")
            elif parts[0] == "END":
                self.active = False
                self.left.setVelocity(0.0)
                self.right.setVelocity(0.0)
                self.core.reset()

    def run(self) -> None:
        print("NR_CONTROLLER_START")
        while self.robot.step(C.TIME_STEP_MS) != -1:
            self.handle_messages()
            ground_raw = [sensor.getValue() for sensor in self.ground]
            prox_raw = [sensor.getValue() for sensor in self.prox]
            if not self.active:
                continue

            reset_row = self.reset_flag
            if reset_row:
                ground_black = (0.0, 0.0, 0.0)
                prox_norm = [0.0] * 8
                left = right = 0.0
                v = [0.0] * N
                trace = [0.0] * N
                spikes = [0] * N
                self.reset_flag = False
            else:
                ground_black = tuple(
                    black_strength(value, self.gs_white, self.gs_black)
                    for value in ground_raw
                )
                prox_norm = [
                    normalized_proximity(value) for value in prox_raw
                ]
                result = self.core.step(ground_black, prox_norm)
                left, right = result.v_left, result.v_right
                v = result.v
                trace = result.trace
                spikes = result.spikes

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
            self.nr_csv.write(
                [
                    self.trial_id,
                    self.step,
                    round(self.step * C.SIM_DT, 4),
                    *[round(v[index], 4) for index in (M, W, J, T, TL, TR, F, A)],
                    *[int(spikes[index]) for index in (M, W, J, T, TL, TR, F, A)],
                    *[round(trace[index], 4) for index in (M, J, TL, TR, F, A)],
                    round(left, 4),
                    round(right, 4),
                    1 if reset_row else 0,
                ]
            )
            self.step += 1

        self.controller_csv.close()
        self.nr_csv.close()


if __name__ == "__main__":
    NrController().run()
