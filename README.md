# KS Mods for Assetto Corsa EVO

![KS Mods: car sounds, dash lights, a trip computer and more](images/hero.png)

![An MX-5 at the Touristenfahrten meeting point at dusk, with KS Dash Lights and the KS Trip Computer gauges on the dashboard](images/in_game.jpg)

Eleven small mods that add the things I missed while driving around: the click of the turn signal, a check engine light, a parking brake that stays on, miles instead of kilometers, and a sunset whenever I want one. They're all free, and you can install only the ones you like.

**[Download the latest version](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/releases/latest)** · [What you need](#what-you-need) · [How to install](#install) · [Something doesn't work](#if-something-doesnt-work) · [Request a mod](#got-an-idea-for-a-mod)

[![Support me on Ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/kevinsilvagnoli)

**See them in action:** the first ten mods in two minutes.

[![Watch the KS Mods video on YouTube: 10 free Assetto Corsa EVO mods](images/video.jpg)](https://youtu.be/4Zs-e7HNQX4)

Tested on game version 0.10.2.

![Switching the ignition on: every dash light comes on for a moment and the trip computer's gauges sweep](images/ignition.gif)

| Mod | What it does | Needs Python |
|---|---|:---:|
| [Car Sounds](#car-sounds) | Turn signal clicks, gear lever, rattles, a hot engine ticking and more | Yes |
| [Dash Lights](#dash-lights) | The small lights of a real dashboard, anywhere on your screen | |
| [Trip Computer](#trip-computer) | Fuel economy, range, distance, time and the car's mileage | |
| [HUD](#hud) | A windshield head-up display in place of the game's gauges | |
| [Look Around](#look-around) | Hold the right mouse button to turn your head | Yes |
| [Parking Brake](#parking-brake) | Tap the handbrake key and it stays on | Yes |
| [Auto Cancel Signals](#auto-cancel-signals) | Turn signals switch off after the turn | |
| [Pop-up Headlights](#pop-up-headlights) | Pop-ups go down when you switch the lights off | |
| [Imperial Units](#imperial-units) | mph, miles, gallons and °F | |
| [Hide Map](#hide-map) | Hides the game's own map | |
| [Sky](#sky) | Time of day and weather, live while you drive (needs EvoForge) | |

There's also [EifelRP](#eifelrp-extended), my extended version of somebody else's great mod.

**Is something missing from this list?** [Tell me what to make next](#got-an-idea-for-a-mod).

---

## Car Sounds

The sounds EVO leaves out, with different recordings for 47 cars.

![Switching single sounds on and off](images/car_sounds_switches.png)

- **Controls:** the turn signal lever clicking back, light switch, wipers, gear lever and paddles, pedals, parking brake.
- **The car:** hot metal ticking after a hard drive, the fuel pump when you turn the key, the radiator fan, brake squeal, rattles over bumps, reverse gear, pop-up headlight motors.
- **Cargo:** pick from 19 things to carry, like a toolbox or a set of tires, and hear them slide around in corners.

**Settings worth trying**

- Every sound has its own switch and its own volume. You hear it while you set it.
- **Cargo:** choose what you carry, and whether it's on the seat or in the trunk.
- **Chime in more cars** gives the old Japanese 65 mph chime to more than just the AE86.
- Got a better recording of your car? Put it in the `my_sounds` folder.

<details><summary>Show the volume and cargo pages</summary>

![Picking cargo in the game: a toolbox, tires and more](images/car_sounds_in_game.jpg)
![Volume of each sound](images/car_sounds_volume.png)
![Picking cargo](images/car_sounds_cargo.png)

</details>

[Download](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/releases/latest/download/KS_Car_Sounds.zip) · [Full guide](KS_Car_Sounds/README.md) · [Changes](KS_Car_Sounds/CHANGELOG.md)

---

## Dash Lights

A row of dashboard lights you can drag anywhere. You barely see them until one comes on.

![Dash Lights above the dashboard of an MX-5 at night: low beam, parking lights, a cold engine and the right turn signal](images/dash_in_game.jpg)

- 28 lights: turn signals, high beam, parking brake, check engine, oil, battery, low fuel, ABS, seat belt and more.
- Switch the ignition on and they all light up for a moment, like in a real car.
- The temperature light is blue while the engine is cold. The headlight light blinks when you leave your lights on.

**Settings worth trying**

- Switch each light on or off. **Light them up** shows them all while you place the row.
- **Shape:** one line, two lines, an arc or a column.
- **Colors:** real ones, or everything amber or white for a calmer look.
- **Unlit icons:** set it to 0 and a light is invisible until it comes on.
- **Each car its own:** every car keeps where you put the row, which lights show and their look.

<details><summary>Show the shapes and the settings</summary>

![The row while driving: lights on, cold engine, low fuel, turning right](images/dash_driving.png)
![Arc](images/dash_arc.png)
![Two lines](images/dash_two.png)
![Choosing the lights](images/dash_settings_lights.png)
![Shape, size and colors](images/dash_settings_look.png)

</details>

[Download](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/releases/latest/download/KS_Dash_Lights.zip) · [Full guide](KS_Dash_Lights/README.md) · [Changes](KS_Dash_Lights/CHANGELOG.md)

---

## Trip Computer

Fuel economy right now and on average, how far the tank will still take you, and the distance and time of your trip. As gauges, as a small window, or both.

![The trip computer gauges on a night drive: range and fuel, economy dial, odometer](images/trip_in_game.jpg)

- The range learns from how you drive, so it drops when you push.
- The dot on the dial is your average. Beat it and the leaf lights up.
- The odometer rolls like a real one, and the bars show how you did over the last miles.
- Everything sweeps up and back down when you switch the ignition on.
- The odometer shows the car's own mileage, the one your garage shows, or the trip.

**Settings worth trying**

- **Show:** window, gauges or both. Each one has its own place on the screen.
- **Each car its own:** every car keeps where you put it and its settings.
- **US or metric.**
- **Dial goes up to:** lower it for a thirsty car, so the dial moves more.
- **Colors:** real ones, or everything amber or white.
- Start a new trip with each car, or only when you press Reset.

<details><summary>Show the window, the other looks and the settings</summary>

![The gauges: range and fuel, economy dial, odometer](images/trip_gauges.png)
![The window](images/trip_list.png)
![The window as one line](images/trip_strip.png)
![Gauges in amber](images/trip_gauges_amber.png)
![Gauges as a line of icons](images/trip_gauges_row.png)
![Settings of the trip](images/trip_settings.png)
![Settings of the gauges](images/trip_settings_gauges.png)

</details>

[Download](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/releases/latest/download/KS_Trip_Computer.zip) · [Full guide](KS_Trip_Computer/README.md) · [Changes](KS_Trip_Computer/CHANGELOG.md)

---

## HUD

A head-up display on the windshield: what you need while driving, in one small piece above the wheel, so you never have to look elsewhere. It can stand in for the game's own speedometer and tire widget.

![KS HUD in an Audi R8 on the windshield: Show everything lights up every piece](images/hud_show_everything.gif)

![Driving with KS HUD: speed, gear, G-forces and the map with the route](images/hud_drive.gif)

![KS HUD in its three styles: Clean, Gauges and Retro](images/hud_styles.png)

- **Three styles:** Clean, like the HUD in a real car. Gauges, thin analog dials with amber needles. Retro, the glowing digital dash of the 80s.
- **Quiet until it matters:** speed, gear and RPM are always there. TC, ABS and ESC light up while they work, the tires take a color only when they're cold or too hot, and fuel and engine temp show when they need you.
- **The map:** the game's own free roam map, beside the HUD. Zoom it with the mouse wheel, double-click it for the world map.
- Dim with the ignition off, and the RPM sweeps up when you switch it on.

**Settings worth trying**

- **Layout:** in one line, compact, or along an arch, in the order you drag the pieces into.
- **Each car its own:** a green Retro HUD for the F40, Gauges for the MX-5. Every car keeps its place and its settings.
- **Hide the game's speedometer and tire widget,** each with its own switch and key.
- **G-forces and pedals,** if you like to see them.

<details><summary>Show the map zoom, more looks and the arch</summary>

![Zooming the map with the mouse wheel](images/hud_map_zoom.gif)
![The HUD on its own: switching on, through the gears with the shift light and ABS, then the styles](images/hud.gif)

![Nine ways to set it up: Clean with just the basics or everything on, Clean in cyan on an arch, Gauges wide or on dark glass, Retro in green, amber or cyan, and the shift light](images/hud_looks.png)
![The arch, bent up and down](images/hud_arch.png)

</details>

[Download](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/releases/latest/download/KS_HUD.zip) · [Full guide](KS_HUD/README.md) · [Changes](KS_HUD/CHANGELOG.md)

---

## Look Around

Hold the right mouse button and move the mouse to turn your head while you drive. Let go and the view stays there. Double-click to look straight ahead again.

![Looking left, right and over the shoulder with the mouse](images/look_around.gif)

It uses the game's own TrackIR support, and it works next to OpenTrack.

**Settings worth trying**

- **Look ahead when I let go** brings your eyes back to the road by itself. Good for a quick look over the shoulder.
- **Mouse button:** the wheel or a thumb button, if you need the right button for something else.
- **Speed and smoothness.** A low smoothness follows your hand exactly, a high one looks better on video.

<details><summary>Show the settings</summary>

![Look Around settings](images/look_around_settings.png)

</details>

[Download](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/releases/latest/download/KS_Look_Around.zip) · [Full guide](KS_Look_Around/README.md) · [Changes](KS_Look_Around/CHANGELOG.md)

---

## Parking Brake

Tap the handbrake key while standing still and the brake stays on. Tap it again to let go. While you drive, the key works as always, so handbrake turns are fine.

![The handbrake lever up between the seats, with the car in gear and standing still](images/parking_brake_in_game.jpg)

There's nothing to set. With Car Sounds installed you also hear the lever.

[Download](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/releases/latest/download/KS_Parking_Brake.zip) · [Full guide](KS_Parking_Brake/README.md) · [Changes](KS_Parking_Brake/CHANGELOG.md)

---

## Auto Cancel Signals

Turn signals switch off after the turn, like in a real car. A lane change leaves them on, also like in a real car.

![The right turn signal switching itself off as the wheel comes back](images/signals.gif)

**Settings worth trying:** how far you have to turn the wheel before it cancels, and how straight the wheel has to be again. Lower both if you drive with a small steering range.

<details><summary>Show the settings</summary>

![Auto Cancel Signals settings](images/signals_settings.png)

</details>

[Download](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/releases/latest/download/KS_Auto_Cancel_Signals.zip) · [Full guide](KS_Auto_Cancel_Signals/README.md) · [Changes](KS_Auto_Cancel_Signals/CHANGELOG.md)

---

## Pop-up Headlights

The game leaves pop-up headlights up when you switch the lights off. This closes them. If you raise them by hand, they stay up until you lower them.

![An MX-5's pop-up headlights going down with the lights off, then up again](images/popups.gif)

Nothing to set, it just works in every car with pop-ups.

[Download](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/releases/latest/download/KS_Popup_Headlights.zip) · [Full guide](KS_Popup_Headlights/README.md) · [Changes](KS_Popup_Headlights/CHANGELOG.md)

---

## Imperial Units

Speed in mph, distances in miles and feet, fuel in gallons, temperature in °F, and horsepower, pounds and lb-ft when you choose a car.

![The gear dial in mph and the fuel in gallons, with the Imperial Units settings open](images/imperial_in_game.jpg)

**Settings worth trying:** each unit has its own switch, so you can have miles but keep liters.

<details><summary>Show the same car before, and the settings</summary>

![Before: km/h and liters](images/imperial_off_in_game.jpg)
![Imperial Units settings](images/imperial_settings.png)

</details>

[Download](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/releases/latest/download/KS_Imperial_Units.zip) · [Full guide](KS_Imperial_Units/README.md) · [Changes](KS_Imperial_Units/CHANGELOG.md)

---

## Hide Map

Hides the free roam mini map, the racing track map or both. Useful when you use another map, or none.

![The mini map in the corner coming back for a moment with the key, then hidden again](images/hide_map.gif)

**Settings worth trying:** set a key that brings the map back when you're lost.

<details><summary>Show the settings</summary>

![Hide Map settings](images/hide_map_settings.png)

</details>

[Download](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/releases/latest/download/KS_Hide_Map.zip) · [Full guide](KS_Hide_Map/README.md) · [Changes](KS_Hide_Map/CHANGELOG.md)

---

## Sky

Change the time of day and the weather while you drive. Drag the sun to sunset, roll in some fog, or let a whole day go by in ten minutes.

![KS Sky: sliders for clouds, rain and fog, the sun on its path through the day, weather icons and moods](images/sky_hud.png)

![KS Sky in the game at dusk, at the Touristenfahrten meeting point](images/sky_in_game.jpg)

- **Drag the sun or the moon** along its path to set the time.
- **Sliders** for clouds, rain and fog, and weather icons for a quick pick.
- **Moods** set everything at once, from Sunrise to Rainy night. **Save this sky** keeps up to nine of your own.
- **Time-lapse:** press play and the sun moves by itself.

It needs [EvoForge](https://www.patreon.com/EvoForge), with its in-game module allowed. EvoForge changes the sky in the game, and KS Sky is the remote for it. Works in single player.

**Settings worth trying**

- **Time-lapse: a day in:** 60 minutes is a whole day in an hour. 10 shows a sunset in about a minute.
- **New weather takes:** no time for photos, a minute for video.
- **Fade away:** set it to 0 % and it disappears while you film. Move the mouse near it and it's back.

<details><summary>Show the time-lapse, rain and the settings</summary>

![A time-lapse from day to night](images/sky_timelapse.gif)
![Rain and fog](images/sky_rain.png)
![The settings](images/sky_settings.png)
![What it says when EvoForge isn't running](images/sky_needs_evoforge.png)

</details>

[Download](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/releases/latest/download/KS_Sky.zip) · [Full guide](KS_Sky/README.md) · [Changes](KS_Sky/CHANGELOG.md)

---

## What you need

| | For which mods |
|---|---|
| Windows 10 or 11, and Assetto Corsa EVO | All of them |
| [ACE UI App Loader](https://github.com/dreasgrech/ACEUIAppLoader/releases/latest) 0.28 or newer, by dreasgrech | All except Parking Brake |
| [Python](https://www.python.org/downloads/) 3.10 or newer | Car Sounds, Look Around and Parking Brake |
| [EvoForge](https://www.patreon.com/EvoForge), with its in-game module allowed (Settings > Online) | Sky |

The app loader puts apps like these into the game. Install it first and check that its side menu shows up.

## Install

1. **Close the game.**
2. Download `KS_Mods_All.zip`, or only the mods you want, from the [latest release](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/releases/latest).
3. Press `Win` + `R`, paste `%USERPROFILE%\Saved Games\ACE` and press Enter.
4. Unzip the download into that folder. Say yes when Windows asks to merge folders.
5. Start the game.

**Car Sounds and Look Around need two more steps**

1. Install Python.
2. Run `Install.bat` in the `ks_car_sounds` folder. It copies a line and opens the game's properties in Steam. Paste the line into **Launch Options**. Then run `Install.bat` in `ks_look_around`, if you use that one.

That one line starts Car Sounds, Look Around and Parking Brake with the game and closes them with it. Nothing runs when you don't play. For Parking Brake alone, you need Python and `Start parking brake.bat`.

**To update,** close the game and unzip the new version over the old one. Your settings stay. To remove a mod, see its full guide.

## Changing the settings

<img src="images/side_menu.png" alt="The side menu with all the mods" width="370">

While driving, move the mouse to the right edge of the screen. The side menu slides in, with a switch for each mod and **OPTIONS** for its settings. Right-clicking the trip computer, the dash lights or the HUD opens theirs directly.

Point at any option, and the line at the bottom of the window tells you what it does.

## If something doesn't work

- **No side menu:** that's the app loader. Its page explains what to do.
- **No sounds, or the view doesn't turn:** look at `log.txt` in `ks_car_sounds` or `ks_look_around`. No new lines there means the line in Steam's Launch Options is missing.
- **A mod stopped working after a game update:** check for a new release here, then for a new version of the app loader.
- **Online:** I made these for free roam and test them there. Parking Brake, Auto Cancel Signals and Pop-up Headlights work your own controls for you, so follow the rules of the server you're on.

Still stuck? [Tell me what happens](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/issues/new?template=2_problem.yml), and add your `log.txt` if there is one.

## Got an idea for a mod?

Let me know! Every mod here started as "I wish the game did that", and yours could be next. Big, small or a little silly, I want to hear it:

- something your real car does that the game doesn't
- an addition to one of these mods, like a new sound, light or gauge
- a small thing that bugs you every time you drive

**[Request a mod](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/issues/new?template=1_mod_idea.yml)** · [See what others asked for](https://github.com/KSilvagnoli/KS_AC_EVO_Mods/issues?q=is%3Aissue+label%3Aenhancement)

Somebody already asked for the same thing? Give it a 👍, so I know what to look at first. I can't promise every idea is possible, but I read all of them. No GitHub account? Leave me a message [on Ko-fi](https://ko-fi.com/kevinsilvagnoli).

## EifelRP, extended

A phone next to the game, with jobs, money, cars and maps for Eifel free roam. The idea and the original are by stralec: **[get the original EifelRP here](https://github.com/stralec/EifelRP)**. My version adds more on top of it and has its own installation, so it isn't part of the releases on this page.

[About my version](EifelRP/README.md) · [Changes](EifelRP/CHANGELOG.md)

## Say thanks

Every KS mod is free and stays free, with nothing held back. If one of them made your drives better, you can [leave a tip on Ko-fi](https://ko-fi.com/kevinsilvagnoli). It's completely optional. [Telling me what you'd like to see next](#got-an-idea-for-a-mod) helps just as much.

## Made with AI

I built these together with AI. The ideas, the decisions and the testing in the game are mine. Claude wrote most of the code and these pages, and GPT edited most of the sounds from the free recordings listed in the sources.

## License and credits

The KS mods are under the [PolyForm Noncommercial License](LICENSE.md): use them, change them and share them, but don't sell them.

- **Recordings** in Car Sounds are CC0 or CC BY 4.0. They're all listed in the `Sources.md` files in its folder and in each sound pack, and they keep their own licenses.
- **ACE UI App Loader** is by [dreasgrech](https://github.com/dreasgrech/ACEUIAppLoader). Most of these mods wouldn't exist without it.
- **Look Around**'s plug-in follows the one from [OpenTrack](https://github.com/opentrack/opentrack).
- **Sky** changes the sky through [EvoForge](https://www.patreon.com/EvoForge), which does the real work.
- **EifelRP** is by [stralec](https://github.com/stralec/EifelRP) and stays under its own [MIT license](EifelRP/LICENSE).

This is fan work. It has nothing to do with KUNOS Simulazioni or 505 Games.
