"""
Starts Assetto Corsa EVO together with the KS mods that need a small program beside the game (KS Car
Sounds, KS Parking Brake and KS Look Around, whichever are installed), and closes them when the game
closes. Steam runs this through the game's launch options:

    "...\\pythonw.exe" "...\\ks_car_sounds\\with_game.py" %command%

Those mods carry the same copy of this file, so one line for Steam is enough, from any of them.
The game always comes first: whatever goes wrong with the mods, it still starts. The game sends
itself through Steam when something else starts it, so this covers other launchers too.

Without a command ("Play with sounds.bat") it opens the game through Steam itself, or joins the game
that is already running. That works without the launch options.

After an update of a mod it also puts the new side menu page into the game, before the game opens:
replacing it while the game runs can crash the game.
"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
HELPERS = tuple(HERE.parent / name / f"{name}.py" for name in ("ks_car_sounds", "ks_parking_brake", "ks_look_around"))
BEFORE_AND_AFTER = HERE.parent / "ks_look_around" / "ks_look_around.py"  # shows the game its plug-in, then tidies up
GAME_EXE = "AssettoCorsaEVO.exe"
STEAM_PLAY = "steam://rungameid/3058630"
OPENS_WITHIN = 300  # seconds; shaders and updates can make the first start slow
NO_WINDOW = 0x08000000
LAUNCHER = 2  # this copy's version: Install.bat of any KS mod spreads the newest copy to the others
PAGES_IN_GAME = HERE.parent / "mods" / "uiresources" / "ACEUIAppLoader"


def plug_in(what: str) -> None:
    if BEFORE_AND_AFTER.is_file():
        try:
            subprocess.run([sys.executable, str(BEFORE_AND_AFTER), what], cwd=BEFORE_AND_AFTER.parent, timeout=15,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=NO_WINDOW if sys.platform == "win32" else 0)
        except (OSError, subprocess.SubprocessError):
            pass


def start_helpers() -> list[subprocess.Popen]:
    running = []
    for script in HELPERS:
        if not script.is_file():
            continue
        try:
            running.append(
                subprocess.Popen(
                    [sys.executable, str(script), "--parent", str(os.getpid())],
                    cwd=script.parent,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=NO_WINDOW if sys.platform == "win32" else 0,
                )
            )
        except OSError:
            pass
    return running


def still_open(name: str) -> bool:
    """Is a program of that name running? The first process of the game may only start the real one.
    Reads tasklist as bytes: its messages come in the language of Windows, in the console's code page
    (German "ausgeführt" broke reading it as text), but the program's name is plain ASCII."""
    if sys.platform != "win32":
        return False
    try:
        found = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {name}", "/NH"], capture_output=True,
                               creationflags=NO_WINDOW, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return False
    return name.lower().encode("ascii", "ignore") in (found.stdout or b"").lower()


def update_pages() -> None:
    """A side menu page belongs to the version of its mod. Only replaces pages that Install.bat put there."""
    for script in HELPERS:
        for page in (script.parent / "ingame").glob("*"):
            in_game = PAGES_IN_GAME / page.name
            try:
                new = (page / "app.json").read_bytes()
                if in_game.is_dir() and (in_game / "app.json").read_bytes() != new and not still_open(GAME_EXE):
                    for file in sorted(page.iterdir(), key=lambda f: f.name == "app.json"):  # app.json last: it marks the version
                        (in_game / file.name).write_bytes(file.read_bytes())
            except Exception:  # noqa: BLE001 - the old page still works, and the game must start
                pass


def play() -> int:
    """Open the game through Steam unless it runs already, and stay until it closes."""
    running = still_open(GAME_EXE)
    if not running:
        update_pages()
        plug_in("--prepare")
        os.startfile(STEAM_PLAY)
    helpers = start_helpers()
    give_up = time.monotonic() + OPENS_WITHIN
    while not running and time.monotonic() < give_up:
        time.sleep(2)
        running = still_open(GAME_EXE)
    while still_open(GAME_EXE):
        time.sleep(3)
    for helper in helpers:
        helper.terminate()
    plug_in("--restore")
    return 0


def main(command: list[str]) -> int:
    if not command:
        return play()
    try:
        update_pages()
        plug_in("--prepare")
    except Exception:  # noqa: BLE001 - whatever goes wrong with the mods, the game still starts
        pass
    game = subprocess.Popen(command)
    helpers = start_helpers()
    code = game.wait()
    try:
        time.sleep(3)
        while still_open(Path(command[0]).name):
            time.sleep(3)
    except (OSError, subprocess.SubprocessError):
        pass
    for helper in helpers:
        helper.terminate()
    plug_in("--restore")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
