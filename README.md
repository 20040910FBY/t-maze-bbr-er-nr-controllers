# F21RO Coursework — CW2 Code Submission

This repository contains **only the CW2 code-submission package** for F21RO. The written report, CW1 feedback and any other coursework files are intentionally not included.

The submission implements and evaluates three robot controllers in a Webots T-maze:

- **BBR** — behaviour-based reactive control (`controllers/bbr`).
- **ER** — an evolutionary-robotics controller with an evolved MLP (`controllers/er` and `models/er_best.json`).
- **NR** — a neurorobotics controller using 19 LIF neurons (`controllers/nr`).

The package also contains the shared supervisor and trial logic, 15 run configurations, the 15 submitted result directories, Webots worlds/PROTOs needed offline, the reproduction helper and the original technical notes.

## Layout

| Path | Contents |
|---|---|
| `code-submission/` | Extracted contents of the submitted ZIP; see its `README.md` for the full file map and reproduction stages |
| `code-submission/controllers/`, `cw2common/` | Controller, supervisor and shared implementation |
| `code-submission/experiments/configs/` | Parameter and seed configuration for each recorded run |
| `code-submission/models/`, `worlds/`, `protos/` | Evolved ER model and Webots T-maze assets |
| `code-submission/results/` | Final submitted run outputs and verification records |

## Environment and use

The original package targets **Python 3.10+ and Webots R2023b**; its executable controllers use only the Python standard library and Webots' `controller` API. Install/get Webots separately. From `code-submission/`, the original instructions begin with:

```bash
python reproduce.py check
python reproduce.py quick
```

Run commands from the directory containing `reproduce.py`, `controllers/` and `experiments/`. The full run sequence, environment checks and per-run verification are documented in `code-submission/README.md`.

This repository is the code package without a full Webots installation, so the complete simulation matrix was not executed during publication. The Python sources were syntax-checked and the published files were checked against the submitted archive.

## Provenance and attribution

- Source: the submitted archive `F21RO-CW2-CODE-SUBMISSION(4).zip`, SHA-256 `339f9aa54db7cbc4908659e1dcb86a6fb1d5b7355f6369d13bdd7f124e1c09ef`.
- The source archive contains 183 files. They were extracted into `code-submission/` without changing their contents. Generated cache files and the local `webots_path.txt` are not included.
- `code-submission/CREDITS.md` and `PROVENANCE.md` are retained verbatim. They record reuse of the F21RO Lab 4 T-maze design, Cyberbotics Webots assets and AI-assisted code.
- Third-party Webots/PROTO assets remain subject to their original notices in the relevant files. No separate licence is asserted over the submitted coursework.

This is a public copy of the code submission only; it is not the full set of assessment materials, and no report is available in this repository.
