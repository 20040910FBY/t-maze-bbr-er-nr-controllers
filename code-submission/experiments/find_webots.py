"""Find Webots and optionally cache its path for run_webots.py.

Usage:
    python experiments/find_webots.py
    python experiments/find_webots.py --write
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cw2common.webots_locator import find_webots


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", default=None, help="path to webots executable")
    parser.add_argument("--write", action="store_true", help="write webots_path.txt")
    args = parser.parse_args()
    try:
        path = find_webots(args.path, ROOT)
    except FileNotFoundError as exc:
        raise SystemExit(str(exc))
    print(path)
    if args.write:
        (ROOT / "webots_path.txt").write_text(str(path) + "\n", encoding="utf-8")
        print(f"wrote {ROOT / 'webots_path.txt'}")


if __name__ == "__main__":
    main()
