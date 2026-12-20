# KS Trip Computer

**Version 1.2.0** for Assetto Corsa EVO 0.10. The numbers a car's trip computer shows, as a small window, as glowing gauges, or both:

- **Right now:** fuel economy at this moment.
- **Average:** fuel economy of the trip.
- **Range:** how far the fuel left takes you, going by how you drove over the last few miles. It turns amber under 30 miles and red under 10.
- **Distance and time** of the trip.
- **Average speed, fuel left and fuel used,** if you switch them on.

In US or metric units. Electric cars show the charge of the battery instead. Display only: it never changes the car or your save.

**[Download](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/releases/latest/download/KS_Trip_Computer.zip)** · [All KS mods](https://github.com/KSilvagnoli/KS_AC_EVO_Mods)

![The mod in the game's menu](https://raw.githubusercontent.com/KSilvagnoli/KS_AC_EVO_Mods/main/images/trip_gauges.png)

## You need

- [ACE UI App Loader](https://github.com/dreasgrech/ACEUIAppLoader) 0.28 or newer

## Install

1. Close the game. Replacing these files while it runs can crash it.
2. Copy `mods` and `Video` from this folder into `Saved Games\ACE` in your user folder. The file in `Video` is empty on purpose: it tells the loader the app is there.
3. Start the game. The app is in the side menu, and in Settings > Gameplay > UI APPS.

**Remove:** delete `mods\uiresources\ACEUIAppLoader\kstripcomputer` and `Video\ACEUIAppLoader-kstripcomputer.settingspreset`.

## Use

Choose **Window, Gauges or Both** at the top of the settings. Each one can be dragged to its own place. Right-click either for the settings.

**The window:** which numbers to show, a list or one line, size and background.

**The gauges:**

- **The dial** is your fuel economy right now. The dot is the average of the trip, and the leaf lights up when you do clearly better than that.
- **On the left** is the fuel and how far it takes you. The pump turns amber under 30 miles and red under 10.
- **On the right** is a rolling odometer. The bars below are your last twelve half miles, the newest on the right. After 999.9 the odometer starts over, like a real one.
- Switch the ignition on and everything sweeps up and back down once.
- **Icons** is a calmer version: one slim line with icons and numbers.
- If the dial hardly moves in your car, lower "Dial goes up to".

**Mileage:** the car's own odometer, the one your garage shows, in the window and on the gauges' odometer. On the road the game doesn't tell the HUD a car's mileage, so the trip computer notes it whenever the garage or car selection shows a car: open a car there once and it knows it from then on, adding what you drive. Switch the odometer to "This trip" for the trip instead. A car it hasn't seen in the garage yet, or one you don't own, shows the trip.

**Each car its own:** every car keeps where you put the window and the gauges, which numbers show and their look, such as a lower "Dial goes up to" for a thirsty car. A car you haven't changed yet takes the last car's, and the first change makes it its own. Units, keys and how a trip starts are shared.

**The trip** starts at zero when you change cars, or only when you press Reset, whichever you choose. It survives menus and restarting the game.

**The range** shows up after the first 1,000 feet or so in a car. After that the mod remembers what that car uses, so next time it's there right away.

**With fuel use switched off** in the game, the economy shows 99.9 and the range stays empty.
