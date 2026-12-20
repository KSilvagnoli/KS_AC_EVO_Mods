# KS Dash Lights

**Version 1.1.0** for Assetto Corsa EVO 0.10. The small lights of a real dashboard, in one row you can put anywhere on the screen. Faint when off, with a soft glow when on.

![All the lights](preview.png)

| Group | Lights |
|---|---|
| Lights | Turn signals, headlights, high beam, pop-up headlights, rain light, wipers, hazards |
| Warnings | Parking brake, seat belt, check engine, oil, battery, temperature, low fuel, tire pressure, hot brakes, service, airbag |
| Driving | ABS, stability, reverse, icy road, 65 mph, shift up, press the pedal to start |
| To go with KS Car Sounds | Fuel pump, hot engine cooling down, cargo |

They behave like the real ones:

- Switch the ignition on and the warning lights come on one after the other, then go out. Check engine, oil and battery stay on until the engine runs.
- The headlight light blinks when you switch the car off and forget the headlights.
- ABS and stability flicker while they work, and stay on when you switched them off.
- The temperature light is blue while the engine is cold and red when it's too hot.
- The parking brake light blinks when you drive off with the brake on.

The mod works on its own. Display only: it never changes the car or your save.

**[Download](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/releases/latest/download/KS_Dash_Lights.zip)** · [All KS mods](https://github.com/KSilvagnoli/KS_AC_EVO_Mods)

## You need

- [ACE UI App Loader](https://github.com/dreasgrech/ACEUIAppLoader) 0.28 or newer

## Install

1. Close the game. Replacing these files while it runs can crash it.
2. Copy `mods` and `Video` from this folder into `Saved Games\ACE` in your user folder. The file in `Video` is empty on purpose: it tells the loader the app is there.
3. Start the game. The app is in the side menu, and in Settings > Gameplay > UI APPS.

**Remove:** delete `mods\uiresources\ACEUIAppLoader\ksdashlights` and `Video\ACEUIAppLoader-ksdashlights.settingspreset`.

## Use

Drag the row where you want it. Right-click it for the settings. Point at an option and the line at the bottom explains it.

**Which lights:** switch each one on or off. A light you switch on shows itself for a moment. "Light them up" shows all of them.

**Look:** one line, two lines, an arc or a column. Size, brightness, glow, how much you see of a light that's off, a dark background, and real colors or all amber or white. Lights a car doesn't have are left out, such as ABS in an AE86.

**Each car its own:** every car keeps where you put the lights and all their settings: which lights show, the look and the speed light. The key is shared. A car you haven't changed yet takes the last car's, and the first change makes it its own. "Use the shared layout" forgets a car's own.

**Good to know**

- The game has no seat belts, so that light goes out by itself after a few seconds.
- The game says nothing about the oil level or worn brakes. The oil light goes by the oil pressure, the brake light by the heat.
- Cargo follows the Cargo page of KS Car Sounds, or a load from an EifelRP job.
