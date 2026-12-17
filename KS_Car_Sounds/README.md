# KS Car Sounds

**Version 1.7.0** for Assetto Corsa EVO 0.10. Adds car sounds the game leaves out:

- **Turn signal lever** clicking back after a turn. 47 cars have their own sound.
- **Parking brake** going on and off. 47 cars, levers and electric switches.
- **Hot engine ticking** after you switch off. It depends on how hard you drove: a gentle trip gives none, a hard drive ticks for several minutes. 45 cars have their own, and race cars borrow a related one.
- **Pop-up headlights** going up and down. All six cars that have them.
- **Cargo** that slides in corners, knocks against the side and rattles over bumps. 19 kinds, on the seat or in the trunk.
- **Gear lever and shift paddles.** The lever sounds as it leaves a gear and as it goes into the next, and quick shifts sound harder. 45 cars.

## You need

- Windows 10 or 11
- [Python](https://www.python.org/downloads/) 3.10 or newer
- [ACE UI App Loader](https://github.com/dreasgrech/ACEUIAppLoader) 0.28 or newer, for the volume sliders in the game
- KS Parking Brake, only for the parking brake sounds

## Install

1. Close the game.
2. Copy the folder `ks_car_sounds` into `Saved Games\ACE` in your user folder.
3. Run `Install.bat` in it. It adds the side menu page, copies a line for Steam and opens the game's properties.
4. Paste the line into **Launch Options**.

The sounds now start and close with the game. Nothing runs when you don't play, and nothing starts with Windows. Other launchers work too, because the game sends itself through Steam.

**Without Launch Options:** start the game with `Play with sounds.bat`. If the game is already running, it adds the sounds to it.

**Update:** copy the new `ks_car_sounds` over the old one. Your settings and own recordings stay. The side menu page updates itself the next time the game starts.

**Remove:** run `Uninstall.bat` and clear the Launch Options before you delete the folder.

## Use

**Volume:** open the side menu in the game and click KS Car Sounds. You hear each volume as you set it. At 0 that sound is off. Switching the app off there mutes everything.

**Cargo:** pick what you carry in the same window, under On board, and whether it's on the seat or in the trunk. You can carry up to six things. It moves when you corner or brake hard enough for its weight and grip.

**With EifelRP:** the mod works without it. An EifelRP version that supports it also tells the mod what's on board and how worn the car is. Then a worn gearbox goes into gear harder, and a worn or damaged engine ticks faster and longer. `board_note.py` explains the note for other programs.

**Your own click:** put a WAV in `my_sounds`, named like the car (`Mazda MX-5 NA.wav`), or `all.wav` for every car.

**Something's wrong:** `Check sounds.bat` tests all sound files. `log.txt` shows what the mod heard and played.

## Credits

The Miata's headlights use "[Pop up headlights.mp3](https://freesound.org/people/TurboTheSergal/sounds/523355/)" by TurboTheSergal, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), edited, filtered, retimed and layered. Its gear lever uses "[Gear Shifts.mp3](https://freesound.org/people/TurboTheSergal/sounds/523348/)" by TurboTheSergal, CC BY 4.0, cut, filtered, resampled, retimed and layered. All other recordings are listed in `Sources.md`, `Handbrake sources.md` and the `Sources.md` inside each zip in `sets`. Keep them with the mod if you share it. Apart from those two Miata recordings, the sounds are edited to suit each car, not recorded in it.
