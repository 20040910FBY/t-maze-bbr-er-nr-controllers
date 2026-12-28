"""Locate a Webots executable without any machine-specific path.

Priority:
1. ``--webots`` argument
2. ``WEBOTS_EXE`` environment variable (full executable path)
3. ``WEBOTS_HOME`` environment variable (installation directory)
4. standard Windows install folders (from ``ProgramFiles``/``LOCALAPPDATA``/
   ``USERPROFILE``) and a top-level or ``Apps``/``Programs``/``Software``/
   ``Tools`` folder on any drive
5. ``webots`` / ``webots.exe`` on PATH
6. ``webots_path.txt`` in the project root (written automatically by
   ``reproduce.py check`` or ``run_webots.py``, or manually by
   ``experiments/find_webots.py --path ... --write``)

The discovered path is cached locally so later commands do not search
again.  No machine-specific drive letter or install path is stored in
the source; the standard-folder names are derived from environment
variables and drive roots at runtime.
"""

from __future__ import annotations

import os
import shutil
import string
from pathlib import Path


def _cached(project_root: Path | None) -> Path | None:
    if project_root is None:
        return None
    cache = project_root / "webots_path.txt"
    try:
        text = cache.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return Path(text) if text else None


def _from_home() -> list[Path]:
    """Return candidate executables under ``WEBOTS_HOME``.

    Covers the Windows install layout (``msys64/mingw64/bin/webots.exe``)
    and the Linux/macOS layout (``webots`` or ``bin/webots``).
    """
    home = os.environ.get("WEBOTS_HOME")
    if not home:
        return []
    base = Path(home)
    return _install_candidates(base)


def _install_candidates(base: Path) -> list[Path]:
    return [
        base / "webots",
        base / "webots.exe",
        base / "bin" / "webots",
        base / "msys64" / "mingw64" / "bin" / "webots.exe",
    ]


def _from_standard_roots():
    """Look in normal per-machine and per-user install folders.

    The roots come from environment variables, so no drive letter or user
    name is stored in this file.  This finds a default Windows install such
    as ``%ProgramFiles%\\Webots`` and the usual per-user install under
    ``%LOCALAPPDATA%\\Programs``.
    """
    roots: list[Path] = []
    for name in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA", "USERPROFILE"):
        value = os.environ.get(name)
        if value:
            roots.append(Path(value))

    seen: set[Path] = set()
    for root in roots:
        for pattern in ("Webots*", "Programs/Webots*"):
            for install_dir in root.glob(pattern):
                if install_dir in seen or not install_dir.is_dir():
                    continue
                seen.add(install_dir)
                yield from _install_candidates(install_dir)


def _from_drive_roots():
    """Find a top-level ``Webots*`` folder on any Windows drive.

    This covers custom installs such as a second drive, without writing a
    drive letter into the source.  Only the drive root is listed, so this
    does not walk the filesystem.
    """
    if os.name != "nt":
        return
    for letter in string.ascii_uppercase:
        root = Path(f"{letter}:\\")
        try:
            if not root.is_dir():
                continue
            for pattern in (
                "Webots*",
                "Apps/Webots*",
                "Programs/Webots*",
                "Software/Webots*",
                "Tools/Webots*",
            ):
                for install_dir in root.glob(pattern):
                    if install_dir.is_dir():
                        yield from _install_candidates(install_dir)
        except OSError:
            continue


def cache_webots(exe: Path, project_root: Path | None) -> Path | None:
    """Remember a discovered executable for later commands.

    The cache is local to this checkout and is deliberately written only
    after a real executable has been found.  It is ignored if the file is
    missing or the path no longer exists.
    """
    if project_root is None:
        return None
    cache = project_root / "webots_path.txt"
    try:
        current = cache.read_text(encoding="utf-8").strip()
    except OSError:
        current = ""
    resolved = str(exe.resolve())
    if current == resolved:
        return cache
    try:
        cache.write_text(resolved + "\n", encoding="utf-8")
    except OSError:
        return None
    return cache


def candidates(cli_path: str | None, project_root: Path | None):
    if cli_path:
        yield Path(cli_path)
    from_env = os.environ.get("WEBOTS_EXE")
    if from_env:
        yield Path(from_env)
    yield from _from_home()
    yield from _from_standard_roots()
    yield from _from_drive_roots()
    on_path = shutil.which("webots") or shutil.which("webots.exe")
    if on_path:
        yield Path(on_path)
    cached = _cached(project_root)
    if cached is not None:
        yield cached


def find_webots(
    cli_path: str | None = None,
    project_root: Path | None = None,
    write_cache: bool = False,
) -> Path:
    """Return the first existing Webots executable.

    There is deliberately no hard-coded install directory.  On a new
    machine, pass --webots, set WEBOTS_HOME/WEBOTS_EXE, put Webots on PATH,
    or let the standard-location scan find a normal install.  When
    ``write_cache`` is true, the found path is saved to ``webots_path.txt``
    so later commands do not need to search again.
    """
    for candidate in candidates(cli_path, project_root):
        if candidate.is_file():
            if write_cache:
                cache_webots(candidate, project_root)
            return candidate
    raise FileNotFoundError(
        "Webots not found. Set WEBOTS_HOME to the Webots installation "
        "directory, set WEBOTS_EXE to the executable, add Webots to PATH, "
        "pass --webots <path>, or run `python experiments/find_webots.py "
        "--path <webots.exe> --write` once."
    )
