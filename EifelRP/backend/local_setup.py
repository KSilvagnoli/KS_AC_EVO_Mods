"""
One-time steps after the 0.2.0 files were copied in: save a copy of the career database before
this version opens it, and unpack the GPS voice clips. Does nothing once both are in place.
"""

from __future__ import annotations

from pathlib import Path
import sqlite3
import zipfile

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "eifelrp_0.2.0_imperial.zip"
SAVE = ROOT / "data" / "eifel_rpg.db"
SAVE_COPY = ROOT / "_backups" / "eifel_rpg_before_0.2.0.db"
LAST_CLIPS = ("frontend/audio/gps/female/d_500ft.ogg", "frontend/audio/gps/male/d_500ft.ogg")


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


def run() -> None:
    _back_up_save()
    try:
        _unpack_voices()
    except (OSError, zipfile.BadZipFile) as exc:
        print(f"[Setup] GPS voice clips not unpacked: {exc}", flush=True)
