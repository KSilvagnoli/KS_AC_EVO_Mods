"""
Installs KS Car Sounds as a mod of its own: its page in the game's side menu, and the line for
Steam that starts the sounds together with the game. `--remove` takes the page out again. Run through Install.bat and
Uninstall.bat. Nothing outside your own user account is changed.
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
APP = "kscarsounds"
APPS = GAME / "mods" / "uiresources" / "ACEUIAppLoader"
MARKER = GAME / "Video" / f"ACEUIAppLoader-{APP}.settingspreset"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAMES = ("KS Car Sounds", "KS Parking Brake")  # version 1.0 started them with Windows
STEAM_PAGE = "steam://gameproperties/3058630"
FIRST_FOLDER = HERE.parent / "ks_signal_sounds"
NO_WINDOW = 0x08000000
STOP = (
    "Get-CimInstance Win32_Process | "
    "Where-Object { $_.Name -like 'py*' -and $_.CommandLine -match 'ks_(signal|car)_sounds\\.py|ks_parking_brake\\.py' } | "
    "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
)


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


def quiet_python() -> Path:
    """Python without a window."""
    path = Path(sys.executable).with_name("pythonw.exe")
    if not path.is_file():
        raise RuntimeError(f"pythonw.exe is missing beside {sys.executable}")
    return path


def stop_running() -> None:
    subprocess.run(["powershell", "-NoProfile", "-Command", STOP], capture_output=True, creationflags=NO_WINDOW, timeout=60)


def forget_windows_start() -> None:
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        for name in RUN_NAMES:
            try:
                winreg.DeleteValue(key, name)
            except FileNotFoundError:
                pass


def add_page() -> bool:
    if not APPS.is_dir():
        return False
    shutil.copytree(HERE / "ingame" / APP, APPS / APP, dirs_exist_ok=True)
    MARKER.parent.mkdir(exist_ok=True)
    MARKER.touch()
    return True


def move_recordings() -> int:
    """Own recordings from the folder the mod had first."""
    moved = 0
    for file in (FIRST_FOLDER / "my_sounds").glob("*.wav"):
        if not (HERE / "my_sounds" / file.name).exists():
            shutil.copy2(file, HERE / "my_sounds" / file.name)
            moved += 1
    return moved


def install() -> None:
    python = quiet_python()
    stop_running()
    forget_windows_start()
    print("Side menu page: " + ("added" if add_page() else "skipped, the ACE UI App Loader is not installed"))
    if moved := move_recordings():
        print(f"Your own recordings: {moved} copied from {FIRST_FOLDER.name}")
    print("Nothing starts with Windows any more.")
    if FIRST_FOLDER.is_dir():
        print(f"The old folder {FIRST_FOLDER} is no longer used. You can delete it.")

    spread_launcher()
    starter = HERE / "with_game.py"
    line = f'"{python}" "{starter}" %command%'
    copy_line(line)
    print("\nLast step, once only. This line is already copied:\n\n" + line)
    print("\nSteam opens the game's properties now. Under General, paste it into LAUNCH OPTIONS (Ctrl+V).")
    os.startfile(STEAM_PAGE)


def remove() -> None:
    stop_running()
    forget_windows_start()
    MARKER.unlink(missing_ok=True)
    shutil.rmtree(APPS / APP, ignore_errors=True)
    print("Removed. Now clear the launch options of the game in Steam, or it keeps starting the sounds.")
    print("Do that before you delete this folder: with the line still there, the game would not start.")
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
