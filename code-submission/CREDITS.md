# Credits / Lab4 reuse

CW2 requires using the Lab4 T-maze arena; ER may reuse Lab4 code with proper
credit. This file records what the submitted code reuses.

## Reused from Lab 4 (F21RO / Heriot-Watt)

- `worlds/t_maze_bbr.wbt`, `worlds/t_maze_er.wbt`, `worlds/t_maze_nr.wbt` and
  `worlds/ground.png`: the submitted T-maze worlds are derived from the Lab4
  T-maze world/floor texture. The geometry, walls, obstacles, reward zones and
  the black mark's x/z/size are unchanged. The submitted worlds differ only in
  the two `controller` fields (our BBR/ER/NR and supervisor) and the local
  `EXTERNPROTO` paths; the original Lab4 world file is not included in this ZIP.
- e-puck configuration: 8 proximity (`ps0`–`ps7`), 3 ground sensors
  (`gs0`–`gs2`), differential wheel motors, emitter/receiver channels 19/20.
- Protocol values taken from the Lab4 supervisor/controller: time step 32 ms,
  trial length 60 s, start pose `[0.007, 0, 0.35]` / rotation
  `[-0.5, 0.5, 0.5, 2.09]`, marker y `-0.0249` (visible, T-Maze B) vs `-0.1`
  (hidden, T-Maze A), sensor order (3 ground + 8 proximity),
  `V_MAX = 3.0 rad/s` from `output * 3`.
- The Lab4 supervisor's reset/marker/communication structure informed
  `supervisor_cw2`; it was rewritten for config-driven headless runs, per-trial
  controller reset and CSV logging.



## Third-party

- e-puck and arena PROTOs: Cyberbotics Webots R2022b assets, copied into
  `protos/` so the world loads offline. They are used with Webots R2023b.
- `protos/textures/`: visual textures referenced by those PROTOs, from the same
  Cyberbotics R2022b tree. Visual only; no sensor, actuator, physics or map
  geometry is changed.
