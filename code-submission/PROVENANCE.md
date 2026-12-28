# Code provenance / reuse record

CW2 requires AI-assisted and reused code to be declared; students remain
responsible for checking and integrating it. This file records the source of
every non-original component in the submitted code.

## Lab 4 material (F21RO / Heriot-Watt)

- `worlds/t_maze_bbr.wbt`, `worlds/t_maze_er.wbt`, `worlds/t_maze_nr.wbt` and
  `worlds/ground.png`: the submitted T-maze worlds are derived from the Lab4
  world/floor texture. Geometry, walls, obstacles, reward zones and black-mark
  x/z are unchanged; only the controller fields and local `EXTERNPROTO` paths
  differ.
- e-puck configuration (8 proximity, 3 ground, motor names, emitter/receiver
  channels 19/20), start pose, marker y positions, 32 ms step, 60 s trial,
  `output*3` wheel bound: taken from the Lab4 world/controller.
- `supervisor_cw2` was informed by the Lab4 `supervisorGA - ER` structure
  (reset/marker/communication), but rewritten for config-driven headless runs,
  per-trial controller reset and CSV logging.
- Lab4 ER code (`epuck_python - ER.py`, `mlp.py`, `ga.py`, `Best.npy`) is
  **not copied** into the submitted code.

## Cyberbotics assets

- `protos/`: e-puck, arena and background PROTOs from Cyberbotics Webots
  R2022b, copied so the world loads offline. Licence: Cyberbotics Webots assets
  licence (see headers in the PROTO files). They are used with Webots R2023b.

## AI-assisted code

- BBR, ER and NR controllers, supervisor, shared logic, launcher, verifier and
  documentation were produced with **Claude Code** used as a coding assistant
  under the CW2 permitted-use rules.
- The student remains responsible for understanding and integrating all
  submitted code.

