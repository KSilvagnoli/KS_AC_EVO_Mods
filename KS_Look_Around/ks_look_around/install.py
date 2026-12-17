"""
Installs KS Look Around: its page in the game's side menu, and the line for Steam that starts it together
with the game. `--remove` takes both out again. Run through Install.bat and Uninstall.bat.
Nothing outside your own user account is changed.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
GAME = Path.home() / "Saved Games" / "ACE"
APP = "kslookaround"
APPS = GAME / "mods" / "uiresources" / "ACEUIAppLoader"
MARKER = GAME / "Video" / f"ACEUIAppLoader-{APP}.settingspreset"
STEAM_PAGE = "steam://gameproperties/3058630"
CAR_SOUNDS = HERE.parent / "ks_car_sounds" / "with_game.py"
NO_WINDOW = 0x08000000


def game_runs() -> bool:
    found = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq AssettoCorsaEVO.exe", "/NH"], capture_output=True, text=True, creationflags=NO_WINDOW
    )
    return "assettocorsaevo.exe" in found.stdout.lower()


def add_page() -> bool:
    if not APPS.is_dir():
        return False
    shutil.copytree(HERE / "ingame" / APP, APPS / APP, dirs_exist_ok=True)
    MARKER.parent.mkdir(exist_ok=True)
    MARKER.touch()
    return True


def install() -> None:
    if HERE.parent != GAME:
        print(f"Note: this folder belongs in {GAME}\n")
    print("Side menu page: " + ("added" if add_page() else "skipped, the ACE UI App Loader is not installed"))
    if CAR_SOUNDS.is_file():
        if "ks_look_around" not in CAR_SOUNDS.read_text(encoding="utf-8"):
            shutil.copy2(HERE / "with_game.py", CAR_SOUNDS)
        print("\nKS Car Sounds is installed. The line you gave Steam for it now starts KS Look Around too, so you are done.")
        return
    python = Path(sys.executable).with_name("pythonw.exe")
    if not python.is_file():
        raise RuntimeError(f"pythonw.exe is missing beside {sys.executable}")
    line = f'"{python}" "{HERE / "with_game.py"}" %command%'
    subprocess.run(["clip"], input=line, text=True, creationflags=NO_WINDOW)
    print("\nLast step, once only. This line is already copied:\n\n" + line)
    print("\nSteam opens the game's properties now. Under General, paste it into LAUNCH OPTIONS (Ctrl+V).")
    os.startfile(STEAM_PAGE)


def remove() -> None:
    MARKER.unlink(missing_ok=True)
    shutil.rmtree(APPS / APP, ignore_errors=True)
    subprocess.run([sys.executable, str(HERE / "ks_look_around.py"), "--restore"], timeout=30, creationflags=NO_WINDOW)
    if CAR_SOUNDS.is_file():
        print("Removed. You can delete this folder now.")
        return
    print("Removed. Now clear the launch options of the game in Steam before you delete this folder:")
    print("with the line still there, the game would not start.")
    os.startfile(STEAM_PAGE)


def main() -> int:
    if sys.platform != "win32":
        print("This is for Windows.")
        return 1
    if game_runs():
        print("Close Assetto Corsa EVO first, then run this again.")
        return 1
    try:
        remove() if "--remove" in sys.argv else install()
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"Stopped: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
