"""
Builds the downloads for a release: one zip per mod, and one with all of them.

    python tools/make_release.py

Every zip is laid out like Saved Games\\ACE, so players unzip it there and they're done (the mods with
an Install.bat also need that). The zips and the release text end up in `dist`. EifelRP isn't part of
this: it has its own installation.
"""
from __future__ import annotations

from pathlib import Path
import re
import shutil
import zipfile

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
GUIDES = "KS Mods guides"
# in the order of the front page
MODS = ("KS_Car_Sounds", "KS_Dash_Lights", "KS_Trip_Computer", "KS_Look_Around", "KS_Parking_Brake", "KS_Auto_Cancel_Signals",
        "KS_Popup_Headlights", "KS_Imperial_Units", "KS_Hide_Map")
PARTS = ("mods", "Video", "ks_car_sounds", "ks_look_around", "ks_parking_brake")
SKIP = {"__pycache__", "log.txt", "settings.json"}
FIRST = f"""KS Mods for Assetto Corsa EVO

1. Close the game.
2. Install the ACE UI App Loader first: https://github.com/dreasgrech/ACEUIAppLoader/releases/latest
3. Unzip everything into Saved Games\\ACE in your user folder. Say yes when Windows asks to merge folders.
4. Car Sounds, Parking Brake and Look Around also need Python: https://www.python.org/downloads/
   Then run Install.bat in ks_car_sounds, and the one in ks_look_around.
5. Start the game. Move the mouse to the right edge of the screen to open the side menu.

More about each mod: the folder "{GUIDES}".
"""


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def title_and_version(mod: str) -> tuple[str, str]:
    text = read(ROOT / mod / "README.md")
    return re.search(r"^# (.+)", text)[1].strip(), re.search(r"\*\*Version ([\d.]+)\*\*", text)[1]


def newest_changes(mod: str) -> str:
    return re.split(r"(?m)^## .*\n", read(ROOT / mod / "CHANGELOG.md"))[1].strip()


def files_of(mod: str) -> list[tuple[Path, str]]:
    found = []
    for part in PARTS:
        for file in sorted((ROOT / mod / part).rglob("*")):
            if file.is_file() and not SKIP & set(file.relative_to(ROOT).parts):
                found.append((file, file.relative_to(ROOT / mod).as_posix()))
    if not found:
        raise SystemExit(f"{mod} has no files")
    return found


def pack(name: str, mods: tuple[str, ...]) -> None:
    with zipfile.ZipFile(DIST / f"{name}.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        for mod in mods:
            for file, inside in files_of(mod):
                out.write(file, inside)
            out.write(ROOT / mod / "README.md", f"{GUIDES}/{title_and_version(mod)[0]}.md")
        out.write(ROOT / "LICENSE.md", f"{GUIDES}/LICENSE.md")
        if len(mods) > 1:
            out.writestr("KS Mods - read me first.txt", FIRST.replace("\n", "\r\n"))


def notes() -> str:
    lines = ["**New here?** Get `KS_Mods_All.zip` for everything, or only the mods you want. How to install them is on the "
             "[front page](https://github.com/KSilvagnoli/KS_AC_EVO_Mods#install).", "",
             "**Updating?** Close the game and unzip over the old files. Your settings stay.", "", "| Mod | Version | Download |", "|---|---|---|"]
    for mod in MODS:
        title, version = title_and_version(mod)
        lines.append(f"| {title} | {version} | `{mod}.zip` |")
    lines += ["", "## Newest changes", ""]
    for mod in MODS:
        title, version = title_and_version(mod)
        lines += [f"**{title} {version}**", "", newest_changes(mod), ""]
    return "\n".join(lines)


def main() -> None:
    shutil.rmtree(DIST, ignore_errors=True)
    DIST.mkdir()
    for mod in MODS:
        pack(mod, (mod,))
    pack("KS_Mods_All", MODS)
    (DIST / "notes.md").write_text(notes(), encoding="utf-8")
    for file in sorted(DIST.iterdir()):
        print(f"{file.stat().st_size / 1e6:7.2f} MB  {file.name}")


if __name__ == "__main__":
    main()
