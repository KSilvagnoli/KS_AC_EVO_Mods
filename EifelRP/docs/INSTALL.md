# Install

EifelRP runs on its own. The in-game apps and the cargo package are extras: without them everything else works.

## 1. Start EifelRP

You need Windows 10 or 11, Assetto Corsa EVO (made for 0.10.1), and [Python 3.10 or newer](https://www.python.org/downloads/) with "Add python.exe to PATH" ticked.

1. Download this repository and put the `EifelRP` folder anywhere on your PC, but not inside the game's folder.
2. Double-click `start_eifelrp.bat`. The first start installs `pywebview` and downloads the road map of the Eifel.
3. Start the game and go into Eifel free roam. The phone shows up there. F10 shows and hides it.

`start_browser_only.bat` runs EifelRP without the phone window. Open the address it prints in a browser. `start_eifelrp.bat --demo` shows everything without the game.

Good to know:

- Your career is in `data/eifel_rpg.db`. Keep that file when you update, and make a copy of it now and then.
- Run only one copy of EifelRP at a time. Two folders have two separate careers.
- You can bring a save from the original EifelRP 0.2.0: close EifelRP and copy `data/eifel_rpg.db` over. The original can still open it afterwards.
- To use your own phone or tablet, see [research/real_phone.md](../research/real_phone.md).

## 2. In-game apps (optional)

| App | Folder | Needed for |
|---|---|---|
| KS Workshop 0.3.0 | `ingame/ksworkshop` | Fitting a saved build, the part list for the Shop, build names in the game |
| KS Weight 1.0.0 | `ingame/ksweight` | Real weight |
| KS Cargo 1.0.0 | `ingame/kscargo` | LOAD CARGO |

`ksgarageprobe` and `ksswapprobe` were only for tests. You don't need them.

The apps need the mod **ACEUIAppLoader** in the game. It is not part of this repository.

**Close the game first.** Changing these files while it runs can crash it.

1. Copy the app's folder, for example `ingame\ksworkshop`, to
   `%USERPROFILE%\Saved Games\ACE\mods\uiresources\ACEUIAppLoader\`
2. In `%USERPROFILE%\Saved Games\ACE\Video\` make an empty file (0 bytes) named after the app:
   `ACEUIAppLoader-ksworkshop.settingspreset`, `ACEUIAppLoader-ksweight.settingspreset` or `ACEUIAppLoader-kscargo.settingspreset`
3. Start EifelRP, then the game.

To update an app, copy its folder again with the game closed. To remove it, delete the folder and the empty file.

## 3. Cargo package (optional)

This is for cargo you can see. It works with the **Mazda MX-5 NA in single player free roam** only. It needs KS Cargo, and KS Weight if the load should weigh something.

**You make the package yourself, on your own PC, from your own game.** It contains copies of small files of the game. **Never share it, upload it or commit it.** That also goes for the `files` folder next to it, if a tool makes one.

1. Close the game.
2. Make a copy of `%USERPROFILE%\Saved Games\ACE\ProfileData`. Your saved cars are in there.
3. Open PowerShell in the `EifelRP` folder and run this, with your own game folder:

   ```
   python tools\make_cargo_all.py "<game folder>\content.kspkg" "$env:USERPROFILE\Saved Games\ACE\mods" "$env:USERPROFILE\eifelrp_cargo"
   ```

   It only reads the game and your mods folder. The output folder has to be outside the game, Saved Games and this project.
4. Copy `EifelRP_Cargo_TEST.kspkg` from the output folder to `%USERPROFILE%\Saved Games\ACE\mods\`.
5. Start the game. In its controls, give **Optional Animation 1, 2 and 3** a key each: single keys, all different, without Ctrl, Shift or Alt. Leave **Optional Animation 4 and 5** without a key.
6. Take the car **Mazda MX-5 NA (EifelRP Cargo)** and check in its customization that **Cargo: All Loads** is fitted. EifelRP treats this car as the MX-5 NA you own.
7. Take a courier job, stop at the pickup and press **LOAD CARGO (EIFELRP)** in the game. At the drop-off press **UNLOAD CARGO (EIFELRP)**.

Make the package again:

- after a game update
- after adding or removing another `.kspkg` mod
- when an update of EifelRP changed the loads. The phone tells you when the package doesn't match.

**Before you play online,** close the game and take the package out of the `mods` folder. Servers check car files and may not let you in with it. EifelRP warns you when it sees the package and a server. Whether a server minds the package has not been tried.

To remove it for good, take the part off the car in the game first, then close the game and delete the package.

## Remove EifelRP

Close it and delete its folder. If you installed them, also remove the in-game apps and the cargo package as described above.
