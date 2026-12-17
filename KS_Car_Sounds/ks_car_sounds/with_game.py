"""
Starts Assetto Corsa EVO together with KS Car Sounds and KS Parking Brake, and closes both when the
game closes. Steam runs this through the game's launch options:

    "...\\pythonw.exe" "...\\ks_car_sounds\\with_game.py" %command%

The game always comes first: whatever goes wrong with the sounds, it still starts. The game sends
itself through Steam when something else starts it, so this covers other launchers too.

Without a command ("Play with sounds.bat") it opens the game through Steam itself, or joins the game
that is already running. That works without the launch options.

After an update of the mod it also puts the new side menu page into the game, before the game opens:
replacing it while the game runs can crash the game.
"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
HELPERS = (HERE / "ks_car_sounds.py", HERE.parent / "ks_parking_brake" / "ks_parking_brake.py")
GAME_EXE = "AssettoCorsaEVO.exe"
STEAM_PLAY = "steam://rungameid/3058630"
OPENS_WITHIN = 300  # seconds; shaders and updates can make the first start slow
NO_WINDOW = 0x08000000
PAGE = HERE / "ingame" / "kscarsounds"
PAGE_IN_GAME = HERE.parent / "mods" / "uiresources" / "ACEUIAppLoader" / "kscarsounds"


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
    """Is a program of that name running? The first process of the game may only start the real one."""
    if sys.platform != "win32":
        return False
    found = subprocess.run(
        ["tasklist", "/FI", f"IMAGENAME eq {name}", "/NH"], capture_output=True, text=True, creationflags=NO_WINDOW
    )
    return name.lower() in found.stdout.lower()


def update_page() -> None:
    """The side menu page belongs to the version of the mod. Only replaces one that Install.bat put there."""
    try:
        new = (PAGE / "app.json").read_bytes()
        if PAGE_IN_GAME.is_dir() and (PAGE_IN_GAME / "app.json").read_bytes() != new and not still_open(GAME_EXE):
            for file in sorted(PAGE.iterdir(), key=lambda f: f.name == "app.json"):  # app.json last: it marks the version
                (PAGE_IN_GAME / file.name).write_bytes(file.read_bytes())
    except (OSError, subprocess.SubprocessError):
        pass  # the old page still works


def play() -> int:
    """Open the game through Steam unless it runs already, and stay until it closes."""
    running = still_open(GAME_EXE)
    if not running:
        update_page()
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
    return 0


def main(command: list[str]) -> int:
    if not command:
        return play()
    update_page()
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
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
