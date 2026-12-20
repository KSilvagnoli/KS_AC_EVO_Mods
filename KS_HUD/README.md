# KS HUD

**Version 0.2.0** for Assetto Corsa EVO 0.10. A windshield head-up display: what you need while driving, in one small piece above the wheel. It can stand in for the game's own speedometer and tire widget.

![Clean, Gauges and Retro](preview.png)

Three styles:

- **Clean:** big speed and gear, a thin RPM arc, and the same realistic lights as KS Dash Lights. Like the HUD in a real car.
- **Gauges:** thin analog dials for car fans. A tachometer with the gear in it, a speedometer, and small fuel and temperature dials. Amber needles.
- **Retro:** the glowing digital dash of the 80s. Seven-segment digits with the unlit 8s faintly behind them, and a bar-graph rev counter that climbs. Best in green or cyan.

Most of it stays quiet until it matters:

| Piece | When it shows |
|---|---|
| Speed, gear, RPM | Always. The RPM flashes when it's time to shift, and on the limiter. |
| TC, ABS, ESC | While they work, and for a moment when you change a level. |
| Tire temps | Four small tires that take a color only when cold (blue) or too hot (red). A flat blinks. |
| Fuel | Under 15%, with what's left and how far it goes. |
| Engine temp | Blue while the engine is still cold, red when it's too hot. |
| G-forces, pedals | If you switch them on. |
| Map | The game's own free roam mini map, moved beside the HUD. Soft, round or square. The mouse wheel zooms it and the zoom stays; a double-click opens the world map. |

Each piece can also be set to Always or Off. Display only: it never changes the car or your save.

**[Download](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/releases/latest/download/KS_HUD.zip)** · [All KS mods](https://github.com/KSilvagnoli/KS_AC_EVO_Mods)

## You need

- [ACE UI App Loader](https://github.com/dreasgrech/ACEUIAppLoader) 0.28 or newer

## Install

1. Close the game. Replacing these files while it runs can crash it.
2. Copy `mods` and `Video` from this folder into `Saved Games\ACE` in your user folder. The file in `Video` is empty on purpose: it tells the loader the app is there.
3. Start the game. The app is in the side menu, and in Settings > Gameplay > UI APPS.

**Remove:** delete `mods\uiresources\ACEUIAppLoader\kshud` and `Video\ACEUIAppLoader-kshud.settingspreset`.

## Use

Drag the HUD where you want it. Right-click it for the settings. Point at an option and the line at the bottom explains it. "Show everything" lights up every piece for a few seconds, so you can place and size it.

- **What shows:** each piece on or off, or only when it matters.
- **Ignition:** the HUD is dim with the ignition off and lights up when you switch it on, with the RPM sweeping up and back down. Set how bright it is at each stage on the Look page; 0 off hides it until you start.
- **Look:** Clean, Gauges or Retro; wide, compact or an arch that bends like the top of a gauge (either way, with the pieces leaning along it or upright). Drag the pieces into the order you want. Size, color (white, green, cyan, amber), warnings in color, brightness, glow, a dark glass behind it, units, and where the map goes.
- **Each car its own:** every car keeps where you put the HUD and all its settings: what shows, the look, the map and the game HUD switches. Units and keys are shared. A car you haven't changed yet takes the last car's, and the first change makes it its own. "Use the shared layout" forgets a car's own.
- **Game HUD:** hide the game's speedometer and the game's tire widget, each with its own switch and its own key. They come back when you switch KS HUD off.

**Good to know**

- G-forces: "Edge of the circle" on the Look page sets how many g reach the edge. 1 g by default; try 0.6 for a road car.
- The mini map is only there in free roam. In races the game has a track map instead, which KS Hide Map can hide.
- The game doesn't say a car's rev limit, so the tachometer learns it the first time you rev high.

Free, and made with AI: the ideas, decisions and testing are mine, Claude wrote the code. If it made your drives better, you can [leave a tip on Ko-fi](https://ko-fi.com/kevinsilvagnoli).
