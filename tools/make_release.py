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
MODS = ("KS_Car_Sounds", "KS_Dash_Lights", "KS_Trip_Computer", "KS_HUD", "KS_Look_Around", "KS_Parking_Brake", "KS_Auto_Cancel_Signals",
        "KS_Popup_Headlights", "KS_Imperial_Units", "KS_Hide_Map", "KS_Sky")
PARTS = ("mods", "Video", "ks_car_sounds", "ks_look_around", "ks_parking_brake")
SKIP = {"__pycache__", "log.txt", "settings.json"}
FIRST = "READ ME FIRST.txt"
GAME = "0.10.2"  # the newest version of the game the mods were tested with
SITE = "https://github.com/KSilvagnoli/KS_AC_EVO_Mods"
TIPS = "https://ko-fi.com/kevinsilvagnoli"
IDEAS = "https://github.com/KSilvagnoli/KS_AC_EVO_Mods/issues/new?template=1_mod_idea.yml"
LOADER = "https://github.com/dreasgrech/ACEUIAppLoader/releases/latest"
PYTHON = "https://www.python.org/downloads/"
EVOFORGE = "https://www.patreon.com/EvoForge"
NEEDS_EVOFORGE = ("KS_Sky",)
NEEDS_PYTHON = ("KS_Car_Sounds", "KS_Look_Around", "KS_Parking_Brake")
NO_LOADER = ("KS_Parking_Brake",)
INSTALLERS = {"KS_Car_Sounds": "ks_car_sounds", "KS_Look_Around": "ks_look_around"}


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


def read_me(mods: tuple[str, ...]) -> str:
    """What's in the zip, what it needs and how to install it, for exactly the mods in it."""
    names = {mod: title_and_version(mod) for mod in mods}
    python = [names[mod][0] for mod in mods if mod in NEEDS_PYTHON]
    loader = any(mod not in NO_LOADER for mod in mods)
    several = len(mods) > 1
    lines = ["KS MODS FOR ASSETTO CORSA EVO" if several else names[mods[0]][0].upper(), "", "What's inside"]
    lines += [f"  {title} {version}" for title, version in names.values()]
    evoforge = [mod for mod in mods if mod in NEEDS_EVOFORGE]
    lines += ["", "What you need", f"  Windows 10 or 11, and Assetto Corsa EVO (tested with {GAME})"]
    if loader:
        lines += ["  ACE UI App Loader 0.28 or newer" + (", for every mod except KS Parking Brake" if several else ""), f"    {LOADER}"]
    if python:
        lines += ["  Python 3.10 or newer" + (f", only for {', '.join(python[:-1])} and {python[-1]}" if several else ""), f"    {PYTHON}"]
    if evoforge:
        lines += ["  EvoForge, with its in-game module allowed (in EvoForge: Settings > Online)" + (", only for KS Sky" if several else ""), f"    {EVOFORGE}"]
    steps = ["Close the game."]
    if loader:
        steps.append("Install the ACE UI App Loader, if you don't have it. Its page explains how.")
    if python:
        steps.append("Install Python, if you don't have it." + (" Skip this if you don't want those three mods." if several else ""))
    steps.append("Press Win + R, paste %USERPROFILE%\\Saved Games\\ACE and press Enter.\n     Unzip everything into that folder. Say yes when Windows asks to merge folders.")
    for mod in mods:
        if mod in INSTALLERS:
            steps.append(f"Run Install.bat in the folder {INSTALLERS[mod]}." + (
                " It copies a line and opens the game's properties\n     in Steam. Paste the line into Launch Options." if mod == "KS_Car_Sounds" or not several else ""))
    if mods == ("KS_Parking_Brake",):
        steps.append('Run "Start parking brake.bat" in the folder ks_parking_brake whenever you play.\n     With KS Car Sounds installed you don\'t need to: it starts this for you.')
    if evoforge:
        steps.append("Start EvoForge" + (" if you use KS Sky" if several else "") + ", and leave it open while you drive.")
    steps.append("Start the game." + (" While driving, move the mouse to the right edge of the screen\n     to open the side menu with the mods and their settings." if loader else ""))
    lines += ["", "How to install"] + [f"  {number}. {step}" for number, step in enumerate(steps, 1)]
    if several:
        lines += ["", "Don't want all of them? Switch a mod off in the side menu, or download only the ones you like."]
    lines += ["", "Updating? Do the same over the old files. Your settings stay.", "", f"More about each mod: the folder \"{GUIDES}\"", f"Pictures, help and new versions: {SITE}",
              f"The mods are free. If you like them, you can leave a tip: {TIPS}", ""]
    return "\n".join(lines)


def pack(name: str, mods: tuple[str, ...]) -> None:
    with zipfile.ZipFile(DIST / f"{name}.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        out.writestr(FIRST, read_me(mods).replace("\n", "\r\n"))
        for mod in mods:
            for file, inside in files_of(mod):
                out.write(file, inside)
            out.write(ROOT / mod / "README.md", f"{GUIDES}/{title_and_version(mod)[0]}.md")
        out.write(ROOT / "LICENSE.md", f"{GUIDES}/LICENSE.md")


def notes() -> str:
    here = f"{SITE}/releases/latest/download"
    lines = [f"## [Download all the mods]({here}/KS_Mods_All.zip)", "", "Or only the ones you want:", "",
             "| Mod | Version | App Loader | Python | EvoForge | |", "|---|---|:---:|:---:|:---:|---|"]
    for mod in MODS:
        title, version = title_and_version(mod)
        lines.append(f"| {title} | {version} | {'' if mod in NO_LOADER else 'Yes'} | {'Yes' if mod in NEEDS_PYTHON else ''} | {'Yes' if mod in NEEDS_EVOFORGE else ''} | [Download]({here}/{mod}.zip) |")
    lines += ["", "## What you need", "", f"- Windows 10 or 11, and Assetto Corsa EVO (tested with {GAME})",
              f"- [ACE UI App Loader]({LOADER}) 0.28 or newer, for the mods marked above",
              f"- [Python]({PYTHON}) 3.10 or newer, for the mods marked above",
              f"- [EvoForge]({EVOFORGE}), with its in-game module allowed, for KS Sky", "",
              f"Each zip has a `{FIRST}` with the steps. They're also on the [front page]({SITE}#install).", "",
              "**Updating?** Close the game and unzip over the old files. Your settings stay.", "",
              f"The mods are free. If you like them, you can [leave a tip on Ko-fi]({TIPS}).", "",
              f"**Got an idea for a mod?** [Let me know]({IDEAS}), the next one could be yours.", "", "## Newest changes", ""]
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
