"""Evolved feedback controller for CW2 Task 2.

The supervisor owns the GA.  It sends ``GENOME <hidden> <weights...>``
before each trial; the controller reconstructs the MLP, reads the ground
and proximity sensors, and writes bounded wheel speeds.  At the end of a
trial it sends ``CONTACT <trial_id> <episodes> <steps>`` so the
supervisor can penalise wall contact in the fitness.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from controller import Robot

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from cw2common import constants as C
from cw2common.er import MLP, ErConfig
from cw2common.judge import collision_episodes
from cw2common.logging_utils import CONTROLLER_HEADER, ER_HEADER, CsvWriter
from cw2common.perception import clip_wheel, normalized_proximity, sensor_vector
from cw2common.protocol import RunConfig

RUN_ID = os.environ.get("CW2_RUN_ID", "unknown")
RESULT_DIR = PROJECT_ROOT / "results" / RUN_ID


class ErController:
    def __init__(self) -> None:
        config_path = os.environ.get("CW2_RUN_CONFIG")
        self.config = (
            RunConfig.from_json(Path(config_path)) if config_path else None
        )
        er_data = dict(self.config.er) if self.config else {}
        self.er_config = ErConfig.from_dict(er_data)
        self.gs_white = float(er_data.get("gs_white", C.GS_WHITE_DEFAULT))
        self.gs_black = float(er_data.get("gs_black", C.GS_BLACK_DEFAULT))
        self.log_steps = bool(er_data.get("log_steps", False))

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
        self.emitter = self.robot.getDevice("emitter")

        self.controller_csv = (
            CsvWriter(RESULT_DIR / "controller.csv", CONTROLLER_HEADER)
            if self.log_steps
            else None
        )
        self.er_csv = (
            CsvWriter(RESULT_DIR / "er.csv", ER_HEADER) if self.log_steps else None
        )
        self.network = MLP(self.er_config.inputs, self.er_config.hidden, 2)
        self.has_genome = False
        self.best_path = PROJECT_ROOT / "models" / "er_best.json"
        if self.config is not None and self.config.mode != "evolve":
            if not self.best_path.exists():
                message = (
                    f"ERROR: ER best model not found: {self.best_path}. "
                    "Run `python reproduce.py check` and restore the submitted "
                    "models/er_best.json before evaluation."
                )
                print(message, file=sys.stderr)
                raise SystemExit(message)
            best = json.loads(self.best_path.read_text(encoding="utf-8"))
            if int(best.get("hidden", self.network.hidden)) != self.network.hidden:
                self.network = MLP(
                    self.er_config.inputs, int(best["hidden"]), 2
                )
            self.network.set_weights(best["weights"])
            self.has_genome = True
            print(f"ER loaded best genome from {self.best_path}")
        self.trial_id = 0
        self.step = 0
        self.active = False
        self.reset_flag = False
        self.contact_flags: list[bool] = []

    def send(self, message: str) -> None:
        self.emitter.send(message.encode("utf-8"))

    def handle_messages(self) -> None:
        while self.receiver.getQueueLength() > 0:
            message = self.receiver.getString()
            self.receiver.nextPacket()
            parts = message.split()
            if not parts:
                continue
            if parts[0] == "GENOME" and len(parts) >= 3:
                hidden = int(parts[1])
                weights = [float(value) for value in parts[2:]]
                if hidden != self.network.hidden:
                    self.network = MLP(self.er_config.inputs, hidden, 2)
                self.network.set_weights(weights)
                self.has_genome = True
            elif parts[0] == "TRIAL" and len(parts) >= 4:
                self.trial_id = int(parts[1])
                self.step = 0
                self.active = True
                self.reset_flag = True
                self.contact_flags = []
                self.left.setVelocity(0.0)
                self.right.setVelocity(0.0)
                print(f"ER trial={self.trial_id}")
            elif parts[0] == "END":
                self.active = False
                self.left.setVelocity(0.0)
                self.right.setVelocity(0.0)
                episodes = len(collision_episodes(self.contact_flags))
                steps = sum(self.contact_flags)
                self.send(f"CONTACT {self.trial_id} {episodes} {steps}")

    def run(self) -> None:
        print("ER_CONTROLLER_START")
        while self.robot.step(C.TIME_STEP_MS) != -1:
            self.handle_messages()
            ground_raw = [sensor.getValue() for sensor in self.ground]
            prox_raw = [sensor.getValue() for sensor in self.prox]
            if not self.active:
                continue

            inputs = sensor_vector(
                tuple(ground_raw), tuple(prox_raw), self.gs_white, self.gs_black
            )
            if self.has_genome:
                outputs = self.network.forward(inputs)
            else:
                outputs = [0.0, 0.0]
            left = clip_wheel(outputs[0] * C.V_MAX)
            right = clip_wheel(outputs[1] * C.V_MAX)

            reset_row = self.reset_flag
            if reset_row:
                left = right = 0.0
                self.reset_flag = False
            self.left.setVelocity(left)
            self.right.setVelocity(right)

            contact = max(normalized_proximity(value) for value in prox_raw) > C.CONTACT_ON
            self.contact_flags.append(contact)
            if self.log_steps:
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
                self.er_csv.write(
                    [
                        self.trial_id,
                        self.step,
                        round(self.step * C.SIM_DT, 4),
                        round(outputs[0], 4),
                        round(outputs[1], 4),
                        1 if contact else 0,
                        1 if reset_row else 0,
                    ]
                )
            self.step += 1

        if self.controller_csv is not None:
            self.controller_csv.close()
        if self.er_csv is not None:
            self.er_csv.close()


if __name__ == "__main__":
    ErController().run()
