"""
One-time steps after the 0.2.0 files were copied in: save a copy of the career database before
this version opens it, and unpack the GPS voice clips. Does nothing once both are in place.
Also starts the KS helpers that are installed (signal sounds, parking brake), for as long as
EifelRP runs.
"""

from __future__ import annotations

import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "eifelrp_0.2.0_imperial.zip"
SAVE = ROOT / "data" / "eifel_rpg.db"
SAVE_COPY = ROOT / "_backups" / "eifel_rpg_before_0.2.0.db"
LAST_CLIPS = ("frontend/audio/gps/female/d_500ft.ogg", "frontend/audio/gps/male/d_500ft.ogg")

GAME_FOLDER = Path.home() / "Saved Games" / "ACE"
HELPERS = {
    "Turn signal sounds": GAME_FOLDER / "ks_signal_sounds" / "ks_signal_sounds.py",
    "Parking brake": GAME_FOLDER / "ks_parking_brake" / "ks_parking_brake.py",
}


def _back_up_save() -> None:
    if not SAVE.is_file() or SAVE_COPY.is_file():
        return
    SAVE_COPY.parent.mkdir(exist_ok=True)
    partial = SAVE_COPY.with_suffix(".partial")
    partial.unlink(missing_ok=True)
    source, copy = sqlite3.connect(SAVE), sqlite3.connect(partial)
    try:
        source.backup(copy)
    finally:
        copy.close()
        source.close()
    partial.replace(SAVE_COPY)
    print(f"[Setup] Career save copied to {SAVE_COPY.relative_to(ROOT)}", flush=True)


def _unpack_voices() -> None:
    if all((ROOT / clip).is_file() for clip in LAST_CLIPS) or not PACKAGE.is_file():
        return
    with zipfile.ZipFile(PACKAGE) as package:
        clips = [n for n in package.namelist() if n.startswith("frontend/audio/") and ".." not in n]
        clips.sort(key=lambda name: name in LAST_CLIPS)
        package.extractall(ROOT, clips)
    print(f"[Setup] Unpacked {len(clips)} GPS voice clips", flush=True)


def _start_helper(name: str, script: Path) -> None:
    if sys.platform != "win32" or not script.is_file():
        return
    subprocess.Popen(
        [sys.executable, str(script), "--parent", str(os.getpid())],
        cwd=script.parent,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    print(f"[Setup] {name} started", flush=True)


def run() -> None:
    _back_up_save()
    try:
        _unpack_voices()
    except (OSError, zipfile.BadZipFile) as exc:
        print(f"[Setup] GPS voice clips not unpacked: {exc}", flush=True)
    for name, script in HELPERS.items():
        try:
            _start_helper(name, script)
        except OSError as exc:
            print(f"[Setup] {name} not started: {exc}", flush=True)
