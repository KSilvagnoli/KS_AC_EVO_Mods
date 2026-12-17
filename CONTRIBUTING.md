# Working in this repository

- One folder per mod, with a `README.md` (what it does, how to install) and a `CHANGELOG.md`. The folder always holds the newest version.
- One commit per new version, named like `KS Car Sounds 1.8.0`, with the changes below it. New features raise the second number, fixes the third.
- The version in the mod, its README, its changelog and the commit must match. The front page doesn't show versions, so it only changes when a mod does something new.
- No `Co-Authored-By` lines in commit messages. How AI was used is on the front page.
- Don't commit settings, logs, saves or paths with a user name.
- Working notes stay out of this repository. `EifelRP/research` is ignored on purpose: keep it on your own computer.
- Every recording, picture or piece of code from someone else is credited, and its license allows sharing.
- Several people and tools push here: fetch first, and only touch your own mod's folder and its section on the front page.
- The pictures in `images` are shots from the game, and the real windows of the mods drawn outside the game. Replace them when a window changes.

## Making a release

On GitHub: **Actions > Make a release > Run workflow.** It packs a zip for every mod and one with all of them, and publishes them with the newest changes of each mod. `python tools/make_release.py` builds the same zips on your own computer, in `dist`.
