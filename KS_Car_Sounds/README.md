# KS Car Sounds

**Version 1.8.2** for Assetto Corsa EVO 0.10. Adds car sounds the game leaves out:

- **Turn signal lever** clicking back after a turn. 47 cars have their own sound.
- **Parking brake** going on and off. 47 cars, levers and electric switches.
- **Hot engine ticking** after you switch off. It depends on how hard you drove: a gentle trip gives none, a hard drive ticks for several minutes. 45 cars have their own, and race cars borrow a related one.
- **Pop-up headlights** going up and down. All six cars that have them.
- **Cargo** that slides in corners, knocks against the side and rattles over bumps. 19 kinds, on the seat or in the trunk.
- **Gear lever and shift paddles.** The lever sounds as it leaves a gear and as it goes into the next, and quick shifts sound harder. 45 cars.
- **Light switch, wiper stalk, high beam and hazard button.** 47 cars, each with its own kind of switch.
- **Clutch and brake pedal,** with a squeak now and then in old cars.
- **Warning tones:** low fuel, the seat belt reminder and the buckle, and headlights left on. Only in cars that have them.
- **Ignition click and fuel pump** when you switch the ignition on. Wait a moment before you start the engine to hear the pump.
- **Radiator fan** that keeps running after you switch off a hot engine. 23 cars.
- **Brake squeal** over the last few feet of a stop. Often with cold brakes, rarely with warm ones.
- **Rattles and creaks** over bumps and in corners. Nearly none in a new car, more in an old or damaged one.
- **Reverse gear whine** that follows your speed, and a tone in modern cars.
- **65 mph chime** in the AE86, as Japanese cars once had. Six more can have it too, see Use.
- **Passengers** who get in, buckle up, gasp and laugh. Only with EifelRP, because the game has no passengers.

**[Download](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/releases/latest/download/KS_Car_Sounds.zip)** · [All KS mods](https://github.com/KSilvagnoli/KS_AC_EVO_Mods)

![The mod in the game's menu](https://raw.githubusercontent.com/KSilvagnoli/KS_AC_EVO_Mods/main/images/car_sounds_switches.png)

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

Open the side menu in the game and click KS Car Sounds. Point at an option and the line at the bottom explains it.

**On and off:** choose which sounds you want. Switching the whole app off in the side menu mutes everything.

**Volume:** how loud each one is. You hear it as you set it.

**65 mph chime:** on the first page, switch on "Chime in more cars" for the 240Z, MX-5 NA, RX-7, NSX-R, S2000 and Supra.

**Cargo:** pick what you carry on the Cargo page, and whether it's on the seat or in the trunk. You can carry up to six things. It moves when you corner or brake hard enough for its weight and grip.

**With EifelRP:** the mod works without it. An EifelRP version that supports it also tells the mod what's on board, who is riding with you and how worn the car is. Then a worn gearbox goes into gear harder, worn brakes squeal more often, a damaged car rattles until you pay for the repair, and a worn engine ticks and runs its fan for longer. `board_note.py` explains the note for other programs.

**Your own click:** put a WAV in `my_sounds`, named like the car (`Mazda MX-5 NA.wav`), or `all.wav` for every car.

**Something's wrong:** `Check sounds.bat` tests all sound files. `log.txt` shows what the mod heard and played.

## Credits

The Miata's headlights use "[Pop up headlights.mp3](https://freesound.org/people/TurboTheSergal/sounds/523355/)" by TurboTheSergal, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), edited, filtered, retimed and layered. Its gear lever uses "[Gear Shifts.mp3](https://freesound.org/people/TurboTheSergal/sounds/523348/)" by TurboTheSergal, CC BY 4.0, cut, filtered, resampled, retimed and layered. All other recordings are listed in `Sources.md`, `Handbrake sources.md` and the `Sources.md` inside each zip in `sets`. Keep them with the mod if you share it. Apart from those two Miata recordings, the sounds are edited to suit each car, not recorded in it.
