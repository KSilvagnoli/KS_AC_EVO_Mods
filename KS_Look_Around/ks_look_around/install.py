"""
Installs KS Look Around: its page in the game's side menu, and the line for Steam that starts it together
with the game. `--remove` takes both out again. Run through Install.bat and Uninstall.bat.
Nothing outside your own user account is changed.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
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
    """Reads tasklist as bytes: its messages come in the language of Windows, in the console's code page
    (German "ausgeführt" broke reading it as text), but the game's name is plain ASCII."""
    try:
        found = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq AssettoCorsaEVO.exe", "/NH"], capture_output=True, creationflags=NO_WINDOW, timeout=30
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return b"assettocorsaevo.exe" in (found.stdout or b"").lower()


def copy_line(line: str) -> None:
    """Onto the clipboard. UTF-16 with its mark, so a user folder like C:\\Users\\Jürgen survives."""
    subprocess.run(["clip"], input=("\ufeff" + line).encode("utf-16-le"), creationflags=NO_WINDOW, timeout=30)


def launcher_version(path: Path) -> int:
    found = re.search(r"^LAUNCHER = (\d+)", path.read_text(encoding="utf-8", errors="replace"), re.M)
    return int(found.group(1)) if found else 1


def spread_launcher() -> None:
    """Steam's line may point at the with_game.py of any KS mod. Every one of them gets the newest copy."""
    mine = HERE / "with_game.py"
    for name in ("ks_car_sounds", "ks_look_around"):
        other = HERE.parent / name / "with_game.py"
        if other.is_file() and other.parent != HERE and launcher_version(other) < launcher_version(mine):
            shutil.copy2(mine, other)


def add_page() -> bool:
    if not APPS.is_dir():
        return False
    shutil.copytree(HERE / "ingame" / APP, APPS / APP, dirs_exist_ok=True)
    MARKER.parent.mkdir(exist_ok=True)
    MARKER.touch()
    return True


def same_folder(a: Path, b: Path) -> bool:
    return os.path.normcase(str(a.resolve())) == os.path.normcase(str(b.resolve()))


def check_place() -> None:
    """The line for Steam holds this folder's path. Run from the zip or from Downloads, it would point at a
    folder that is gone once the mod is moved, and Steam could not start the game at all."""
    if not same_folder(HERE.parent, GAME):
        raise RuntimeError(
            f"this folder is in the wrong place:\n  {HERE}\n\n"
            f"Move the folder ks_look_around into\n  {GAME}\n"
            "then run Install.bat again from there. Nothing was changed."
        )


def check_python() -> Path:
    """Steam can't always start the Python from the Microsoft Store: its pythonw.exe is only a link that
    Windows opens for apps. A line pointing there can keep the game from starting."""
    python = Path(sys.executable).with_name("pythonw.exe")
    if "windowsapps" in (sys.executable + str(python)).lower():
        raise RuntimeError(
            "this is the Python from the Microsoft Store, and Steam can't always start it.\n"
            "Install Python from https://www.python.org/downloads/ (tick \"Add python.exe to PATH\"),\n"
            "then run Install.bat again. Nothing was changed."
        )
    if not python.is_file():
        raise RuntimeError(f"pythonw.exe is missing beside {sys.executable}")
    return python


def install() -> None:
    check_place()
    python = None if CAR_SOUNDS.is_file() else check_python()  # checked before anything is changed
    print("Side menu page: " + ("added" if add_page() else "skipped, the ACE UI App Loader is not installed"))
    spread_launcher()
    if CAR_SOUNDS.is_file():
        print("\nKS Car Sounds is installed. The line you gave Steam for it now starts KS Look Around too, so you are done.")
        return
    line = f'"{python}" "{HERE / "with_game.py"}" %command%'
    copy_line(line)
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
