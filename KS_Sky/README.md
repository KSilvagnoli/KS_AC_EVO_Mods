# KS Sky

**Version 0.2.1** for Assetto Corsa EVO 0.10. Change the time of day and the weather while you drive.

**[Download](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/releases/latest/download/KS_Sky.zip)** · [All KS mods](https://github.com/KSilvagnoli/KS_AC_EVO_Mods)

![KS Sky: sliders for clouds, rain and fog, the sun on its path through the day, weather icons and moods](https://raw.githubusercontent.com/KSilvagnoli/KS_AC_EVO_Mods/main/images/sky_hud.png)

- **Drag the sun or the moon** along its path to set the time. Sunset is one drag away.
- **Sliders** for clouds, rain and fog, and **six weather icons** for a quick pick.
- **Moods** set everything at once: Sunrise, Bright day, Golden hour, Blue hour, Starry night, Foggy morning, After the rain and Rainy night.
- **Save this sky** keeps up to nine of your own moods, with your own names.
- **Time-lapse:** press play and the sun moves by itself. You choose how long a whole day takes.
- Fold away the parts you don't use. When you leave it alone, it fades.

## You need

- [ACE UI App Loader](https://github.com/dreasgrech/ACEUIAppLoader) 0.28 or newer
- [EvoForge](https://www.patreon.com/EvoForge), with its in-game module allowed (in EvoForge: Settings > Online). KS Sky is the remote, EvoForge is what changes the sky in the game. Leave it open while you drive.

Works in single player. On a server, the server decides the sky.

## Install

1. Close the game. Replacing these files while it runs can crash it.
2. Copy `mods` and `Video` from this folder into `Saved Games\ACE` in your user folder. The file in `Video` is empty on purpose: it tells the loader the app is there.
3. Start EvoForge, then the game. The app is in the side menu, and in Settings > Gameplay > UI APPS.

**Remove:** delete `mods\uiresources\ACEUIAppLoader\kssky` and `Video\ACEUIAppLoader-kssky.settingspreset`.

## Settings

**The sky**
- **New weather takes:** none, 15 seconds, a minute or five. The clock always jumps.
- **Time-lapse: a day in:** 5 to 240 minutes. 60 is a whole day in an hour. It stops by itself after two days.
- **Clock:** 12 or 24 hours.
- **Give the sky back to the game:** the weather goes back to the one you started the drive with.
- **Keys** to show or hide KS Sky, to go to the next mood, and to start or stop the time-lapse.

**Looks**
- **Size**, **colors** (real, amber or white), **glow**, how much you see of the **unlit parts**, and a dark **background** for a bright road.
- **Fade away:** how long after the mouse leaves it fades, and how much stays visible.

Point at any option, and the line at the bottom of the window tells you what it does.

## If it doesn't change anything

KS Sky says what's missing in its window:

- **EvoForge isn't running:** open EvoForge and leave it open.
- **EvoForge's module isn't in the game:** in EvoForge, Settings > Online, allow the in-game DLL. Then restart the game.
- **Almost there:** drive off first, then the sky is yours.

## Good to know

- The road doesn't get wet or dry while you drive. The game only sets that when a drive starts. "After the rain" pours for a minute, then clears.
- A big jump from night to day can flash white for a second while your eyes adjust in the game.

## Credits

- [EvoForge](https://www.patreon.com/EvoForge) does the real work. KS Sky only tells it what you want.
- [ACE UI App Loader](https://github.com/dreasgrech/ACEUIAppLoader) by dreasgrech.
