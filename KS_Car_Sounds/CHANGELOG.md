# KS Car Sounds changelog

## 1.8.3, 2026-12-20
- Fixed: Install.bat, and the line in Steam, crashed on Windows in German and other languages. It read the list of running programs in the wrong code page ("ausgeführt").
- The line copied for Steam keeps letters like ä, ö and ü in your user folder.
- Install.bat gives the other KS mods the newest copy of `with_game.py`, since the line in Steam may point at any of them.

## 1.8.2, 2026-12-17
- Also starts KS Look Around with the game, if that is installed. One line in Steam is enough for all KS mods.

## 1.8.1, 2026-12-16
- Fixed: no sound at all when the first version of this mod, `ks_signal_sounds`, was running too. Some EifelRP versions start it.
- `log.txt` now says so when a second copy stops, or when the old program is still running.

## 1.8.0, 2026-12-16
- New: light switch, wipers, high beam and hazard button. Pedals. Warning tones. Ignition click and fuel pump. Radiator fan. Brake squeal. Rattles and creaks. Reverse gear. 65 mph chime. Passengers. Each has its own volume.
- With EifelRP, the passenger and the car's wear and damage now change what you hear. Without it, rattles follow the damage the game shows.
- Switch each sound on or off by itself. It keeps its volume for when you want it back.
- The settings window has three pages: On and off, Volume, and Cargo. Point at an option and the line at the bottom explains it, with an example.
- Fixed: opening a menu could start the engine ticking as if you had switched off the engine.

## 1.7.0, 2026-12-16
- EifelRP can now also say how worn and damaged the car is, and who the passenger is.
- A worn gearbox goes into gear harder now and then. A worn or damaged engine ticks faster and longer after a hard drive.
- The passenger and the car's wear show in `log.txt`. Faults you haven't found yet stay out of it.
- Cargo no longer gets taken out and put back when the note is read at the moment it's replaced.

## 1.6.1, 2026-12-16
- The shifter's credits are complete.
- Paddles are quieter than the gear lever, and choosing reverse or drive no longer clicks.
- The shifter is a bit quieter overall.
- Took out the logger for live data (`live_notes.py`). Everything it was for is checked.

## 1.6.0, 2026-12-16
- New: the gear lever leaving a gear and going into the next, reverse, and shift paddles, with their own volume.
- Before sharing: the shifter's full list of recordings is still missing in `sets/shifter.zip`.

## 1.5.0, 2026-12-16
- New: cargo that slides, knocks and rattles. 19 kinds, picked in the side menu, on the seat or in the trunk.
- Another program, such as EifelRP, can say what's on board.
- The settings window is sorted into groups. Engine ticking starts at 85% for new installs.

## 1.4.0, 2026-12-16
- New: pop-up headlight motors for the MX-5 NA, RX-7, NSX-R, AE86, 288 GTO and Countach, with their own volume.
- They follow the headlights themselves, so they also sound when you flash the high beams or move them by hand.

## 1.3.0, 2026-12-16
- New: hot engine ticking after a hard drive, with its own volume.
- The side menu page now updates itself before the game starts.

## 1.2.0, 2026-12-16
- Several sounds at once. Before, a new sound cut off the last one.
- Ready for loops, fades and pitch changes.
- Finds the sound device again when it was unplugged.

## 1.1.0, 2026-12-16
- New: parking brake sounds. New name, was KS Signal Sounds.
- Volumes in the game's side menu.
- Starts with the game through Steam, independent of EifelRP and not with Windows.
- The side menu page in this folder calls itself 1.0.1.

## 1.0.0, 2026-12-16
- The turn signal lever clicks back after a turn, with its own sound for 47 cars.
- In the folder `ks_signal_sounds`. Started with `Start signal sounds.bat`.
