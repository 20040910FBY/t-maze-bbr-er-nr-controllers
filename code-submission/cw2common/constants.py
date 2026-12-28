"""Protocol and arena constants shared by controllers and the verifier.

All distances are metres, angles radians, speeds rad/s, time seconds.
Values come from the Lab 4 world unless marked "calibrate".
"""

from __future__ import annotations

PROTOCOL_VERSION = "v2"  # v2: reward zone at the arm end (edge 0.35)

# Control loop
TIME_STEP_MS = 32
SIM_DT = TIME_STEP_MS / 1000.0
TRIAL_SECONDS = 60.0
TRIAL_STEPS = int(round(TRIAL_SECONDS / SIM_DT))  # 1875

# Actuator bound used by the Lab 4 template (output * 3)
V_MAX = 3.0
WHEEL_RADIUS_M = 0.0205
WHEEL_BASE_M = 0.052

# Lab 4 supervisor reset pose
START_TRANS = (0.007, 0.0, 0.35)
START_ROT = (-0.5, 0.5, 0.5, 2.09)

# Black mark: visible = T-Maze B (turn right), hidden = T-Maze A (turn left)
MARK_VISIBLE = (0.01, -0.0249, 0.193)
MARK_HIDDEN = (0.01, -0.1, 0.193)

# Arena geometry (from the Lab 4 world; do not change)
JUNCTION_Z = -0.10
STEM_CENTER_X = 0.0085
ARM_CENTER_Z = -0.16
REWARD_Z_LOW = -0.2124
REWARD_Z_HIGH = -0.1074
REWARD_X_EDGE = 0.35          # v2: outer ~7 cm of each arm (near the end wall)
WRONG_ARM_Z = -0.12
WRONG_ARM_X = 0.15
SHORTEST_PATH_M = 0.75        # start -> junction -> zone edge (D0001 calibration)

# Sensors
PROX_RAW_MAX = 4095.0
GS_RAW_MIN = 300.0            # observed device range; calibrate in M1
GS_RAW_MAX = 1000.0
GS_WHITE_DEFAULT = 840.0      # observed on white floor; calibrate
GS_BLACK_DEFAULT = 300.0      # expected on black mark; calibrate
GS_BLACK_THRESHOLD = 0.6      # normalized black strength (raw < ~516)
MARKER_CONFIRM_STEPS = 10     # ~0.32 s; rejects the A start dark-texture patch

# Contact / wall-hug definitions
CONTACT_ON = 0.4              # normalized proximity
CONTACT_OFF = 0.3
CONTACT_CONFIRM_STEPS = 3
WALL_HUG_CLEAR_STEPS = int(round(0.5 / SIM_DT))   # 16
RECOVERY_CLEAR_STEPS = int(round(0.3 / SIM_DT))   # 9
STUCK_SPEED_SUM = 0.1         # |vL| + |vR| below this is stopped
STUCK_STEPS = int(round(0.5 / SIM_DT))

# Terminal stuck if the robot has not moved for this long
STUCK_TERMINAL_STEPS = int(round(5.0 / SIM_DT))
STUCK_TERMINAL_EPS_M = 0.005

# Protocol
EARLY_STOP_ON_TERMINAL = True
PROX_NAMES = tuple(f"ps{i}" for i in range(8))
GROUND_NAMES = ("gs0", "gs1", "gs2")
