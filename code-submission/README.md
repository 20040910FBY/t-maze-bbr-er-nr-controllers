# F21RO CW2 — Code Submission

This ZIP is the **code submission** for F21RO CW2.  It contains the three final
controllers, the Webots assets they need, their parameters/seeds, the evolved
model and the final results.

### Folder structure

```text
F21RO-CW2-CODE-SUBMISSION/
├─ README.md
├─ reproduce.py
├─ requirements.txt
├─ CREDITS.md / PROVENANCE.md
├─ controllers/
│  ├─ bbr/
│  ├─ er/
│  ├─ nr/
│  └─ supervisor_cw2/
├─ cw2common/
├─ experiments/
│  └─ configs/
├─ worlds/
├─ protos/
│  └─ textures/
├─ models/
└─ results/
```

### What each folder contains

| Path | What it contains and what it is for |
|---|---|
| `controllers/bbr/` | The final Task 1 BBR controller. `bbr.py` connects Webots sensors and wheel motors; `bbr_core.py` implements the three behaviours (AvoidObstacle > TurnAtJunction > FollowCorridor). |
| `controllers/er/` | The final Task 2 ER controller. `er.py` receives a genome from the supervisor and uses the MLP to compute wheel speeds; the MLP and GA are implemented in `cw2common/er.py`. Evaluation loads `models/er_best.json`. |
| `controllers/nr/` | The final Task 3 NR controller. `nr.py` feeds the sensor readings into 19 LIF neurons and decodes wheel speeds; `nr_core.py` defines the neuron connections and encoder/decoder, and `cw2common/lif.py` implements membrane potential, leak, threshold, spike and reset. |
| `controllers/supervisor_cw2/` | The shared experiment referee: each trial resets the robot, sets the A/B marker, sends start/end messages, and records pose and outcome. In ER training it also runs the GA. |
| `cw2common/` | Shared code that avoids duplicating logic across controllers: constants (32 ms, 60 s, `V_MAX`), the A/B trial protocol, sensor normalisation, success/failure judgement, arena geometry, LIF, MLP/GA, CSV logging and the Webots locator. |
| `experiments/` | Experiment tools and configs: `run_webots.py` launches Webots; `find_webots.py` locates it; `verify_run.py`/`verify_er.py` check results; `nr_replay.py` runs the 3.D replay; `configs/` holds the 15 JSON files with the parameters and seed for each run. |
| `worlds/` | The three T-maze worlds. Their geometry is identical; only the controller field differs (`bbr`, `er`, `nr`). `ground.png` is the floor texture. |
| `protos/` | The Webots model library: e-puck, arena, background and material PROTOs; `textures/` holds the images they reference. They are local so the worlds load offline without machine paths or network access. |
| `models/` | `er_best.json`: the best ER model from the D0037 training run (112 weights, generation 26, fitness 118.977). D0041, D0058 and D0076 load it for evaluation. |
| `results/` | The 15 final run directories. Each has `summary.json` (result summary), `config.json` (parameters and seed), `meta.json` (environment) and `verify.json` (PASS/FAIL check). D0037 also has the training trials and fitness history; D0069 also has the per-step sensor/neural logs needed for replay. |
| Root files | `README.md` is the instruction file; `reproduce.py` is the one-command reproduction helper; `requirements.txt` states the dependencies; `CREDITS.md` / `PROVENANCE.md` record Lab4/Cyberbotics reuse and AI-assisted code. |

Generated when you re-run (not part of the ZIP): `results/REPRO_*`, `repro_reports/`, `__pycache__/`, `webots_path.txt`.

Only the final version of each controller is included.

**Where to start:** see section “1. Quick Start”; run
`python reproduce.py check`, then `quick`, then `run --group all --mode gui`.
All commands must be run from the project root (the folder containing
`README.md`, `reproduce.py`, `controllers/` and `experiments/`).

---

## 1. Quick Start

Open a terminal in this folder.  You need **Python 3.10+** and **Webots R2023b**.

**Important — Webots uses Python for the controllers.**  Webots R2023b does
**not** bundle a Python interpreter.  The `python` (Windows) or `python3`
(Linux/macOS) command must be on `PATH`, and Webots Preferences must point to
that same working Python 3.10+ interpreter.  If `python reproduce.py check`
reports `webots_python` PASS, the command is available; if it fails, install
Python or add it to `PATH` before running `quick`/`run`.  If Webots Preferences
uses a custom interpreter, make sure that same interpreter is the one resolved
as `python`/`python3` in the terminal.

### Where to run the commands

Run every command in this README from the **project root** — the folder that
contains `README.md`, `reproduce.py`, `controllers/` and `experiments/`.

If your terminal is somewhere else, `cd` into this folder first:

```powershell
cd "<path-to-F21RO-CW2-CODE-SUBMISSION>"
```

Do **not** run the commands from `experiments/` or `controllers/`; paths such as
`experiments/configs/...` and `models/er_best.json` are relative to the project root.

### Run order (follow the stages)

#### 1. Environment preflight — run first

**Run first:**

```bash
python reproduce.py check
```

What it does: preflight only.  It does **not** start Webots, does **not** run
the robot and does **not** create new results.  It checks:

- **Python 3.10+ and Webots R2023b** — the required environment;
- **Webots controller Python** — `python` or `python3` on `PATH`, with a working
  version output; Webots R2023b does not bundle one, so this is a separate
  preflight item;
- **the ER model** (`models/er_best.json`) — the best model produced by the ER
  (evolutionary robotics) training run; its SHA256 is a file fingerprint used to
  confirm the model has not been replaced or corrupted.  If it is missing, an ER
  evaluation controller now exits with a clear error instead of silently driving
  with zero weights;
- **the three worlds** (`worlds/t_maze_bbr.wbt`, `t_maze_er.wbt`,
  `t_maze_nr.wbt`) and their controllers (`bbr`/`er`/`nr` plus
  `supervisor_cw2`), including that no GPS node is present;
- **the 15 configs** with their seeds, and **the 15 submitted result
  summaries**: each `experiments/configs/<run_id>.json` must have a matching
  `results/<run_id>/summary.json` (the result summary for that run);
- **absolute paths** (none should be present) and **imports** (only the Python
  standard library and the Webots API are allowed).

**Webots discovery and cache.**  `check` searches for Webots in this order:

1. `--webots <path>` (if you pass it);
2. `WEBOTS_EXE` (full executable path);
3. `WEBOTS_HOME` (installation folder);
4. common install folders such as `%ProgramFiles%\Webots*`,
   `%ProgramFiles(x86)%\Webots*`, `%LOCALAPPDATA%\Programs\Webots*` and
   `%USERPROFILE%\Webots*`;
5. a `Webots*` folder on any Windows drive, at the root or under `Apps`,
   `Programs`, `Software` or `Tools` (for example `D:\Webots` or
   `D:\Apps\Webots`);
6. `webots` / `webots.exe` on `PATH`;
7. the existing `webots_path.txt` cache.

When it finds an executable, it writes `webots_path.txt` (one line, the full
path) so `quick` and `run` reuse the same Webots without searching again.  This
cache is local to the machine and is **not** a result file: it is safe to delete
with `python reproduce.py clean`, and it is not part of the submitted ZIP.

If Webots is not found, `check` reports a `webots` FAIL and prints the ways to
configure it; rerun with `--webots` once and the path will be cached.  The
command prints PASS/FAIL and returns exit code 0 only when all checks pass.
It does not install Python or Webots; those must already be installed.

Order: this is step 1; run it before any simulation.  It is not a hard
prerequisite for `quick`/`run`, but if it fails, fix the environment and do not
continue.

#### 2. Short smoke test — run after step 1 passes

**Run after `check` passes:**

```bash
python reproduce.py quick
```

What it does: runs Webots.  It runs `D0030` (BBR, 20 trials) under a new
`REPRO_D0030_2026-12-04_m2_bbr_formal_v3_<UTC>` id, then runs `verify_run.py`
and compares with the expected 20/20.  It writes
`results/REPRO_D0030_2026-12-04_m2_bbr_formal_v3_<UTC>/`; about 1–3 minutes.

Order: if `quick` fails, do not start step 3; fix the error first.

#### 3. Full evaluation — run after step 2 passes

**Run after `quick` passes:**

```bash
python reproduce.py run --group all --mode gui
```

What it does: runs Webots.  It runs the 14 evaluation configs, each under a new
`REPRO_...` id, verifies each run and compares its counts with the submitted
`summary.json`.  It writes `repro_reports/<UTC>/report.{json,md}`.

GUI: each run opens Webots.  Press **Play**, wait until all trials finish, then
close Webots; `reproduce.py` waits for you (it adds `--wait` internally), then
verifies the run and starts the next one.  For unattended runs, use
`python reproduce.py run --group all --mode fast` instead.

These 14 evaluation runs are grouped by task below.

#### Task 1 — BBR: behaviour rules for the T-maze

Task 1 asks for a behaviour-based controller (1.A), your own subsumption
architecture (1.B), and an explanation of the behaviours, priorities and
dependencies without storing the marker or turn direction in a separate memory
variable (1.C).  Simply put: the robot must avoid the walls, turn left in
T-Maze A (no black marker) and turn right in T-Maze B (black marker), and reach
the correct reward zone.

- `D0030_..._m2_bbr_formal_v3` (**Task 1.A/1.B/1.C**) — the standard test: A
  and B are each run 10 times (20 trials) with the same start pose, sensors,
  wheel-speed limit and 60 s limit.
- `D0032_..._marker_on_A` (**supports Task 1.C**) — counterfactual: T-Maze A
  normally has no marker, but the marker is forced ON, to check whether BBR
  really uses the marker to choose the turn.
- `D0033_..._marker_off_B` (**supports Task 1.C**) — counterfactual: T-Maze B
  normally has a marker, but it is forced OFF, to check whether BBR really uses
  the marker to choose the turn.

#### Task 2 — ER: evolve a neural-network controller

Task 2 asks for a population-based evolutionary algorithm plus a feedback
controller (2.A), the full evolutionary loop — initialisation, fitness, parent
selection, mutation/crossover, replacement and stopping (2.B) — and a report of
fitness progression and variation (2.C).  Simply put: a small neural network
drives the robot, and a GA searches for good weights by running many Webots
trials; fitness rewards reaching the correct reward zone and penalises
collisions, wrong turns and timeouts.

`D0037` is the ER training run.  The **“D0037 model” is the best model found by
that ER training**, saved as `models/er_best.json` (112 weights, generation 26,
fitness 118.977).  D0037 itself is not one of the 14 evaluations; the ER
evaluations `D0041` and `D0058` use this saved model.

- `D0041_..._er_eval_v1_D0037` (**Task 2 evaluation evidence**) — uses the D0037
  model on A and B, 10 trials each (20 trials).
- `D0058_..._er_eval_v1_D0037_30t` (**Task 2 main evaluation**) — the same D0037
  model on A and B, 30 trials each (60 trials).

#### Task 3 — NR: a closed-loop LIF spiking network

Task 3 asks for an explicit LIF network (membrane potential, leak, threshold,
spike, reset) that uses neural dynamics — not a turn flag — to remember the
marker (3.A), a genuine closed loop with neural traces (3.B), two one-at-a-time
parameter changes (3.C), and a replay experiment that breaks the loop (3.D).
Simply put: the spiking network must sense the floor and walls, keep the
left-or-right cue in its own neural state, and drive the wheels to the correct
reward zone.

- `D0069_..._nr_baseline` (**Task 3.A/3.B; also the 3.D replay source**) — NR
  baseline on A and B, 10 trials each.  It also records `controller.csv` and
  `nr.csv` for the replay.
  - 3.D replay (no Webots): `python experiments/nr_replay.py --run-id D0069_2026-12-04_nr_baseline`
    (writes a new `results/D0069.../replay_<UTC>/` folder; add `--out <dir>` to choose
    a different location, so the submitted `replay/` is not overwritten)
- `D0072_..._nr_vth_1p2` (**Task 3.C**) — changes only the threshold from 1.0
  to 1.2; A/B ×10.  This run is used to observe how a higher threshold changes
  neural activity, memory and turning.
- `D0073_..._nr_gprox_4p0` (**Task 3.C**) — changes only the proximity gain from
  3.0 to 4.0; A/B ×10.  This run is used to observe the effect of a stronger
  sensor gain on the two mazes.

#### Task 4 — fair comparison of BBR, ER and NR

Task 4 asks for all three controllers under identical conditions (start pose,
sensors, wheel limits, 60 s), reporting success, wrong turns, collisions/wall
contact, completion time and path/effort, plus one shared perturbation
(±5° start yaw) for robustness.  Simply put: run each controller 30 times per
maze on the baseline, then repeat with a small starting-orientation
perturbation, and compare who is reliable and where they fail.

- `D0074_..._t4_bbr_30` (**Task 4, BBR baseline**) — A/B ×30.
- `D0074_pert_..._t4_bbr_30` (**Task 4, BBR ±5°**) — A/B ×30.
- `D0076_..._t4_er_30` (**Task 4, ER baseline**) — A/B ×30.
- `D0076_pert_..._t4_er_30` (**Task 4, ER ±5°**) — A/B ×30.
- `D0078_..._t4_nr_30` (**Task 4, NR baseline**) — A/B ×30.
- `D0078_pert_..._t4_nr_30` (**Task 4, NR ±5°**) — A/B ×30.


**Alternative A — run in three groups.**  If you do not want one long command,
run these three groups **in this order**; together they cover all 14 runs with
no duplicates:

```bash
# 1) BBR: 5 runs (D0030, D0032, D0033, D0074, D0074_pert)
python reproduce.py run --group bbr --mode gui

# 2) ER: 4 runs (D0041, D0058, D0076, D0076_pert)
python reproduce.py run --group er --mode gui

# 3) NR: 5 runs (D0069, D0072, D0073, D0078, D0078_pert)
python reproduce.py run --group nr --mode gui
```

GUI: each run opens Webots; press Play, wait for the trials, close Webots;
`reproduce.py` waits for you and then verifies before starting the next run.

Order: `bbr` → `er` → `nr`.  If one batch fails, fix it before starting the
next.

**Alternative B — run the 14 evaluation runs one by one.**  This is the most
fine-grained option: each run gets its own new id, and you verify it immediately.
Run them in this order (1 → 14):

```bash
# 1) D0030 — BBR formal, A/B x10 (20 trials)
python experiments/run_webots.py --config experiments/configs/D0030_2026-12-04_m2_bbr_formal_v3.json --run-id REPRO_D0030 --mode gui --wait
python experiments/verify_run.py --run-id REPRO_D0030

# 2) D0032 — BBR marker forced ON in T-Maze A
python experiments/run_webots.py --config experiments/configs/D0032_2026-12-04_m2_bbr_ablation_v3_marker_on_A.json --run-id REPRO_D0032 --mode gui --wait
python experiments/verify_run.py --run-id REPRO_D0032

# 3) D0033 — BBR marker forced OFF in T-Maze B
python experiments/run_webots.py --config experiments/configs/D0033_2026-12-04_m2_bbr_ablation_v3_marker_off_B.json --run-id REPRO_D0033 --mode gui --wait
python experiments/verify_run.py --run-id REPRO_D0033

# 4) D0041 — ER evaluation, A/B x10
python experiments/run_webots.py --config experiments/configs/D0041_2026-12-04_er_eval_v1_D0037.json --run-id REPRO_D0041 --mode gui --wait
python experiments/verify_run.py --run-id REPRO_D0041

# 5) D0058 — ER evaluation, A/B x30
python experiments/run_webots.py --config experiments/configs/D0058_2026-12-04_er_eval_v1_D0037_30t.json --run-id REPRO_D0058 --mode gui --wait
python experiments/verify_run.py --run-id REPRO_D0058

# 6) D0069 — NR baseline, A/B x10
python experiments/run_webots.py --config experiments/configs/D0069_2026-12-04_nr_baseline.json --run-id REPRO_D0069 --mode gui --wait
python experiments/verify_run.py --run-id REPRO_D0069

# 7) D0072 — NR 3.C, v_th=1.2
python experiments/run_webots.py --config experiments/configs/D0072_2026-12-04_nr_vth_1p2.json --run-id REPRO_D0072 --mode gui --wait
python experiments/verify_run.py --run-id REPRO_D0072

# 8) D0073 — NR 3.C, g_prox=4.0
python experiments/run_webots.py --config experiments/configs/D0073_2026-12-04_nr_gprox_4p0.json --run-id REPRO_D0073 --mode gui --wait
python experiments/verify_run.py --run-id REPRO_D0073

# 9) D0074 — Task 4 BBR baseline
python experiments/run_webots.py --config experiments/configs/D0074_2026-12-04_t4_bbr_30.json --run-id REPRO_D0074 --mode gui --wait
python experiments/verify_run.py --run-id REPRO_D0074

# 10) D0074_pert — Task 4 BBR, ±5° start yaw
python experiments/run_webots.py --config experiments/configs/D0074_pert_2026-12-04_t4_bbr_30.json --run-id REPRO_D0074_PERT --mode gui --wait
python experiments/verify_run.py --run-id REPRO_D0074_PERT

# 11) D0076 — Task 4 ER baseline
python experiments/run_webots.py --config experiments/configs/D0076_2026-12-04_t4_er_30.json --run-id REPRO_D0076 --mode gui --wait
python experiments/verify_run.py --run-id REPRO_D0076

# 12) D0076_pert — Task 4 ER, ±5° start yaw
python experiments/run_webots.py --config experiments/configs/D0076_pert_2026-12-04_t4_er_30.json --run-id REPRO_D0076_PERT --mode gui --wait
python experiments/verify_run.py --run-id REPRO_D0076_PERT

# 13) D0078 — Task 4 NR baseline
python experiments/run_webots.py --config experiments/configs/D0078_2026-12-04_t4_nr_30.json --run-id REPRO_D0078 --mode gui --wait
python experiments/verify_run.py --run-id REPRO_D0078

# 14) D0078_pert — Task 4 NR, ±5° start yaw
python experiments/run_webots.py --config experiments/configs/D0078_pert_2026-12-04_t4_nr_30.json --run-id REPRO_D0078_PERT --mode gui --wait
python experiments/verify_run.py --run-id REPRO_D0078_PERT
```

Order: 1 → 14.  If one run fails, fix it before starting the next.  `--wait`
makes each command wait until you close Webots, so the following
`verify_run.py` command runs only after the trials finish.

**What `verify_run.py` checks.**  It does **not** re-run Webots.  It reads
`results/<run_id>/meta.json`, `summary.json`, `supervisor.csv` and
`controller.csv`, and checks:

- **files and headers** — both CSVs exist, are non-empty and contain the required columns;
- **summary size** — `summary.json`'s `n` equals the number of trials;
- **per-trial outcome** — recomputes the outcome from the supervisor poses and compares it with the recorded `outcome` and `outcome_step`;
- **reset row** — the first controller row has `step=0`, `reset=1` and zero wheel speeds;
- **row count** — supervisor and controller row counts differ by at most 2 per trial;
- **sensor values** — all ground/proximity/wheel values are finite, and raw ground/proximity values are within 0–4095;
- **wheel bound** — `|v_left| + |v_right| <= 2 * V_MAX`;
- **final counts** — recomputed success/wrong_turn/timeout/stuck counts match `summary.json`.

It then writes `results/<run_id>/verify.json` with `status` PASS/FAIL, the list
of checks and the recomputed per-trial metrics (path length/efficiency, turn
error, wheel effort, collisions, wall-hug, contact fraction, etc.).  It uses the
shared `cw2common/judge.py` outcome rule; it is a consistency check, not a
completely separate judge implementation.

It does **not** check the model SHA256, Webots version, world files, config
seeds, absolute paths or imports — those are covered by `reproduce.py check`.
It needs the per-step CSVs, so it applies to a fresh run; the compact submitted
results cannot be re-verified without re-running.

**How to read its result.**  Look at two things:

- `status`: `PASS` means all checks passed; `FAIL` means at least one failed.
- `outcome_counts`: compare `recomputed` with `summary`.  If they are identical
  and `status` is `PASS`, this run is a **successful reproduction** of the
  submitted counts.  If they differ or the status is `FAIL`, it is **not** a
  successful reproduction; check that the run finished and that the config/seed
  match the original.

`wrong_turn` inside a trial check is a trial result, not a verify failure;
`status` is the verify verdict.

#### 4. ER training — run last (optional)

**Run after step 3:**

```bash
python reproduce.py run --group all --include-training
```

What it does: `--group all --include-training` first re-runs **all 14 evaluation
runs** (the same 540 trials as step 3), then re-runs `D0037` ER training (the
training run explained under Task 2 above).  It temporarily overwrites
`models/er_best.json`; the helper backs it up and restores it.  This is the
longest option: budget the evaluation time plus the 30×30 training run.

Order: it temporarily overwrites `models/er_best.json`; the helper backs it up
and restores it.  Run it last, not concurrently with other runs.

On Linux/GRID use `python3` if `python` is not on `PATH`:

```bash
python3 reproduce.py check
```

If Webots is not found automatically, set its installation directory:

```powershell
# Windows PowerShell
$env:WEBOTS_HOME = "<Webots installation directory>"
python reproduce.py check
```

```bash
# Linux / GRID
export WEBOTS_HOME=/path/to/webots
python3 reproduce.py check
```

### Specifying the Webots executable

**If Webots is in a custom nested folder** (for example `D:\Apps\Webots` or
`D:\Tools\Webots`), automatic discovery may not find it.  In that case pass
`--webots` once; `check` caches the path in `webots_path.txt`, so later
`quick` / `run` commands do not need the flag again.

If Webots is not found automatically, pass `--webots` with the **full path to
the Webots executable** (not the installation directory).  `check`, `quick`
and `run` accept this option; `list` and `clean` do not need Webots.

```powershell
# Windows (quote the path if it contains spaces)
python reproduce.py check --webots "D:\Webots\msys64\mingw64\bin\webots.exe"
python reproduce.py quick --webots "D:\Webots\msys64\mingw64\bin\webots.exe"
python reproduce.py run --group all --webots "D:\Webots\msys64\mingw64\bin\webots.exe"
```

```bash
# Linux / GRID
python3 reproduce.py check --webots /path/to/webots
python3 reproduce.py quick --webots /path/to/webots
```

For a manual controller run, `experiments/run_webots.py` accepts the same flag:

```powershell
python experiments/run_webots.py --config experiments/configs/D0030_2026-12-04_m2_bbr_formal_v3.json --run-id REPRO_BBR --mode fast --webots "D:\Webots\msys64\mingw64\bin\webots.exe"
```

If you do not want to pass `--webots` every time, use an environment variable:

| What you set | What it should point to | Example | When to use |
|---|---|---|---|
| `WEBOTS_EXE` | the Webots **executable file** itself | Windows: `...\msys64\mingw64\bin\webots.exe`; Linux: `/path/to/webots` | you know the exact executable path |
| `WEBOTS_HOME` | the Webots **installation folder** (not the executable) | Windows: `D:\Webots`; Linux: `/path/to/webots` | you know the install folder; the script looks for `webots`/`webots.exe` inside it |

The locator tries these in order and uses the first one that exists:

1. `--webots <path>` — the path you typed on this command;
2. `WEBOTS_EXE` — the executable path from the environment;
3. `WEBOTS_HOME` — the installation folder from the environment;
4. standard install folders such as `%ProgramFiles%\Webots` and
   `%LOCALAPPDATA%\Programs\Webots` (Windows), derived from environment
   variables so no machine-specific path is stored in the code;
5. a `Webots*` folder on any Windows drive, at the root or under `Apps`,
   `Programs`, `Software` or `Tools` (for example `D:\Webots` or
   `D:\Apps\Webots`);
6. `PATH` — the `webots` / `webots.exe` command the terminal can already find;
7. `webots_path.txt` — the local cache written automatically by
   `reproduce.py check` or `run_webots.py`, or by
   `find_webots.py --write`.

So on a normal Webots install, `python reproduce.py check` is enough: it finds
Webots, caches it, and `quick`/`run` reuse it.  If Webots is in a non-standard
place, pass `--webots` once; `check` will cache that path too.


### Run modes

- `--mode gui --wait`: opens Webots and waits until you close it; press Play,
  wait for the trials, close Webots; the next command then runs.  The GUI
  commands above use this mode.
- `--mode gui` (without `--wait`): opens Webots and returns immediately; run
  `verify_run.py` yourself after closing Webots.
- `--mode fast`: no rendering; waits for completion and writes the results.

`reproduce.py` adds `--wait` automatically when you pass `--mode gui`, so
`python reproduce.py run --group all --mode gui` is safe.  If you use
`run_webots.py` directly and type the commands one by one, the verify command
will not run until you type it; if you paste or script the two commands
together, add `--wait` so verify does not run too early.

### Run rules

- Always use a new `REPRO_...` run id.  A submitted run id stops with
  `run already completed`.
- Do not double-click a `.wbt`; launch through `run_webots.py` because the
  supervisor needs `CW2_RUN_CONFIG`.
- `D0037` training overwrites `models/er_best.json`.  `reproduce.py
  --include-training` backs it up and restores it automatically.  If you call
  `run_webots.py` directly with an `evolve` config, it now writes
  `results/<run_id>/er_best.before.json` before training and restores the
  original if the run exits non-zero; on success the new model is kept and the
  backup remains in the run folder.

### Where results are written

Every command writes to a predictable place:

| Command | New folder / file | What is inside |
|---|---|---|
| `python reproduce.py check` | `webots_path.txt` (local cache, optional) | Prints PASS/FAIL; writes no result files. If Webots is found, the path is cached here so `quick`/`run` reuse it. Delete with `python reproduce.py clean`. |
| `python reproduce.py quick` | `results/REPRO_D0030_2026-12-04_m2_bbr_formal_v3_<UTC>/` | One BBR D0030 run: `config.json`, `meta.json`, `summary.json`, `controller.csv`, `bbr.csv`, `supervisor.csv`, console logs in fast mode, and `verify.json` |
| `python reproduce.py run --group ...` | one `results/REPRO_<original>_<UTC>/` per run, plus `repro_reports/<UTC>/report.json` and `report.md` | Each run has its own result files; the report compares the new counts with the submitted `summary.json` |
| `python experiments/run_webots.py ... --run-id NEW` | `results/NEW/` | `config.json`, `meta.json`, `summary.json`, the per-step CSVs and console logs in fast mode |
| `python experiments/verify_run.py --run-id NEW` | `results/NEW/verify.json` | PASS/FAIL report for that run; no new folder |
| `python experiments/verify_er.py --run-id NEW` | `results/NEW/verify.json` | PASS/FAIL report for an ER training run |
| `python experiments/nr_replay.py --run-id D0069...` | `results/D0069.../replay_<UTC>/replay.csv` and `replay_summary.json` (or `--out <dir>`) | Offline replay comparison; does not overwrite the submitted `replay/` |
| `python experiments/find_webots.py --write` | `webots_path.txt` in the project root | Optional cache of the Webots path |
| `python reproduce.py clean` | none | Deletes generated `__pycache__`, `.pyc` and `webots_path.txt`; `--all` also deletes `repro_reports/` |

`repro_reports/` and `results/REPRO_*` are working outputs from a re-run.  They are
**not** the 15 submitted final results and are excluded from the ZIP.

---

## 2. Expected results

| Run | Task | n | Result |
|---|---|---|---|
| `D0030_..._m2_bbr_formal_v3` | Task 1 BBR | 20 | 20/20 (A 10/10, B 10/10) |
| `D0032_..._marker_on_A` | Task 1 BBR counterfactual | 10 | 0/10 wrong_turn |
| `D0033_..._marker_off_B` | Task 1 BBR counterfactual | 10 | 0/10 wrong_turn |
| `D0037_..._er_v1_on_v2` | Task 2 ER training | 1800 | best 118.977 at gen 26 |
| `D0041_..._er_eval_v1_D0037` | Task 2 ER eval | 20 | 19/20 (A 9/10, B 10/10) |
| `D0058_..._er_eval_v1_D0037_30t` | Task 2 ER eval | 60 | 59/60 (A 29/30, B 30/30) |
| `D0069_..._nr_baseline` | Task 3 NR baseline / 3.D | 20 | 20/20 |
| `D0072_..._nr_vth_1p2` | Task 3.C parameter | 20 | 0/20 (stuck) |
| `D0073_..._nr_gprox_4p0` | Task 3.C parameter | 20 | 10/20 (A 10/10, B 0/10) |
| `D0074_..._t4_bbr_30` | Task 4 BBR | 60 | 60/60 |
| `D0074_pert_..._t4_bbr_30` | Task 4 BBR ±5° | 60 | 60/60 |
| `D0076_..._t4_er_30` | Task 4 ER | 60 | 59/60 (A 29/30, B 30/30) |
| `D0076_pert_..._t4_er_30` | Task 4 ER ±5° | 60 | 47/60 (A 19/30, B 28/30) |
| `D0078_..._t4_nr_30` | Task 4 NR | 60 | 60/60 |
| `D0078_pert_..._t4_nr_30` | Task 4 NR ±5° | 60 | 40/60 (A 26/30, B 14/30) |

Every submitted run directory has a `verify.json` check report.  Its
`status: PASS` means that run's own logs and summary agree: the outcomes, reset
rows, sensor ranges, wheel-speed bound and counts all passed the checks.  Each
run directory keeps four small files:

- `summary.json` — the result summary: number of trials, success/wrong-turn/
  timeout/stuck counts, and each trial's outcome.
- `config.json` — the exact parameters and seed used for that run.
- `meta.json` — the environment record: Python, Webots version and protocol.
- `verify.json` — the PASS/FAIL check report described above.

`D0037` also keeps `er_trials.csv` (the 1800 training trials) and
`fitness_history.csv` (best/mean/std per generation).  `D0069` keeps
`controller.csv`, `nr.csv`, `supervisor.csv` and `replay/replay_summary.json`
because the 3.D replay needs the recorded sensors and neural traces.  `D0072`
and `D0073` keep `controller.csv`, `nr.csv` and `supervisor.csv`; the six Task 4
runs keep `supervisor.csv` and `controller.csv`.

For these runs, the per-step logs allow the trajectory, terminal outcome, path
length, collision/wall-contact metrics and the NR neural traces to be recomputed
directly from the ZIP.  The remaining runs (`D0030`, `D0032`, `D0033`,
`D0037`, `D0041`, `D0058`) keep the four compact files; `D0037` also keeps its
training tables.

`verify_run.py` needs `supervisor.csv` and `controller.csv`.  For the six Task 4
runs and `D0069`/`D0072`/`D0073`, these files are present, so those runs can be
re-verified directly.  For the remaining compact runs, use
`reproduce.py run --group ...` (or `run_webots.py`) to create a fresh run, then
run `verify_run.py` on it.

---

## 3. Seeds, parameters and results

All final configs are in `experiments/configs/`; each JSON contains the full
parameters and seed.

| Controller | Config | Seed | Result |
|---|---|---|---|
| BBR | `D0030_...` | 20261204 | 20/20 |
| BBR | `D0074_...` / `_pert` | 20261204 | 60/60 / 60/60 |
| ER | `D0037_...` | run seed 20261204 / GA seed 20261204 | best 118.977 |
| ER | `D0041_...` | 20261299 | A 9/10, B 10/10 |
| ER | `D0058_...` | 20261299 | A 29/30, B 30/30 |
| ER | `D0076_...` / `_pert` | 20261204 | 59/60 / 47/60 |
| NR | `D0069_...` | 20261204 | 20/20 |
| NR | `D0072_...` | 20261204 | 0/20 |
| NR | `D0073_...` | 20261204 | A 10/10, B 0/10 |
| NR | `D0078_...` / `_pert` | 20261204 | 60/60 / 40/60 |

`run seed` controls the trial seeds (the actual trial seed is `seed + trial_id`);
`GA seed` controls the ER evolutionary search (initial population, selection,
crossover, mutation).  Both are integer seeds, not dates.


---

## 4. Environment and allowed libraries

- **Python 3.10+** and **Webots 2023b** (the version supported by the GRID
  computers).  The submitted code was tested on Windows 11 + Webots R2023b.
- The submitted executable code uses only the **default Python libraries** and
  the **Webots Python API** (`controller`).  No TensorFlow/HuggingFace or other
  forbidden libraries.
- `requirements.txt` records that no third-party Python package is required.
- matplotlib is only for report/poster figures; figure scripts are not required.

---

## 5. Code organisation and provenance

- Each controller is a separate directory; shared supervisor and public code are
  separate.
- `cw2common/er.py` is the EA; `cw2common/lif.py` is the SNN; `cw2common/`
  also holds constants, protocol, perception, judge, arena and logging.
- `experiments/configs/` has one JSON per run (parameters + seed);
  `reproduce.py` is the one-command entry point; `verify_run.py`/`verify_er.py`
  validate results.
- All paths are relative to the project root (`Path(__file__)`); no hard-coded
  local paths.
- AI-assisted and Lab4-reused code is declared in `CREDITS.md` /
  `PROVENANCE.md`.
