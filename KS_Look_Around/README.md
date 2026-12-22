# KS Look Around

**Version 1.0.2** for Assetto Corsa EVO 0.10. Turn your head with the mouse while you drive.

- **Hold the right mouse button** and move the mouse to look around.
- **Let go** and the view stays where you left it.
- **Double-click the right button** to go back to your own seat and view settings.

Works in the views from inside the car. Head tracking with OpenTrack keeps working next to it: the two add up.

**[Download](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/releases/latest/download/KS_Look_Around.zip)** · [All KS mods](https://github.com/KSilvagnoli/KS_AC_EVO_Mods)

![The mod in the game's menu](https://raw.githubusercontent.com/KSilvagnoli/KS_AC_EVO_Mods/main/images/look_around_settings.png)

## You need

- Windows 10 or 11
- [Python](https://www.python.org/downloads/) 3.10 or newer
- [ACE UI App Loader](https://github.com/dreasgrech/ACEUIAppLoader) 0.28 or newer, for the settings in the game

## Install

1. Close the game.
2. Copy the folder `ks_look_around` into `Saved Games\ACE` in your user folder.
3. Run `Install.bat` in it. It adds the settings page. With KS Car Sounds installed you're done now.
4. Without it, `Install.bat` copies a line for Steam and opens the game's properties. Paste the line into **Launch Options**.

**Remove:** run `Uninstall.bat`. If you pasted a line into the Launch Options for this mod, clear it before you delete the folder.

## Settings

Open the side menu in the game and click KS Look Around. Point at an option and the line at the bottom explains it.

- **Mouse button:** right, wheel or one of the thumb buttons.
- **Speed and smoothness.**
- **Look ahead when I let go:** the view goes back to the road by itself.
- **Flip left and right, flip up and down.**

## How it works

The game supports TrackIR, a head tracker. `NPClient64.dll` in this folder is a small plug-in that answers the game the way a TrackIR does, and `ks_look_around.py` tells it how far you turned the view. The mod doesn't change any game files or the game's memory.

The game finds the plug-in through one value in the registry of your user account, the same one OpenTrack and TrackIR use. The mod sets it right before the game starts and puts the old value back once the game has the plug-in, so head tracking in your other games stays as it was.

The source of the plug-in is in `source`, with the line to build it.

**If the view doesn't turn:** look in `log.txt` in the mod's folder. It says whether the game loaded the plug-in and what the mouse did. If the view turns much faster or slower than you want even at the end of the slider, check the TrackIR sensitivity in the game's settings.

**If the game won't start after you pasted the line:** clear the Launch Options and the game starts as usual. Then check that the folder is in `Saved Games\ACE`, that Python comes from python.org and not the Microsoft Store, and run `Install.bat` again for a new line.

**Real TrackIR hardware:** don't use this mod together with it. While the mod runs, the game listens to the mod's plug-in instead.

## Credits

The plug-in's functions and data layout follow the NPClient library of [OpenTrack](https://github.com/opentrack/opentrack) by Stanislaw Halik and others. TrackIR is a trademark of NaturalPoint, who have nothing to do with this mod.
