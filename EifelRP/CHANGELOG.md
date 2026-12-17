# Changelog

All notable changes to **EifelRP** are listed here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and releases use Semantic Versioning (`v0.1.x` for bug fixes & tweaks, `v0.2.0`+ for major feature updates).

> **Updating EifelRP without losing your save:** Copy the new files over your existing `EifelRP` folder. Your save `data/eifel_rpg.db` is never part of this repository, so your balance, garage, rank, NurbTaxi license, and FM Radio favorites stay intact.

---

Versions 0.3.0 and up are Kevin's extended version. They start from the original EifelRP 0.2.0 by stralec. All of them were built on one day, so the dates are the same; the order is what counts. "Not tried in the game yet" is the state when 0.15 was made.

## [0.15.3] - 2026-12-16

### Fixed
- EifelRP no longer starts the old turn signal sounds and the parking brake program. The old sound program kept KS Car Sounds from running, so there was no sound at all, and the parking brake stopped working as soon as EifelRP was closed. KS Car Sounds starts with the game and takes care of both.

## [0.15.2] - 2026-12-16

### Fixed
- The cargo package crashed the game as soon as it opened its car list. The cargo car's menu pictures were stored in a way the game can't load. The package leaves them out now, so the cargo car may have no picture in the list until the game makes one. **If you built a package with 0.15.1 or older, build it again and replace the old one with the game closed.**

## [0.15.1] - 2026-12-16

### Changed
- Made for KS Car Sounds 1.8.0, which now has sounds for passengers, wear and damage too. The doors and the seat belt wait until the car is below 2 mph, so they are heard even if you roll slowly to the pickup.
- The app shows its own version number.

## [0.15.0] - 2026-12-16

### Added
- Your own company: after €45,000 earned with jobs and 20 jobs done, found it for €10,000 and send up to three drivers out with your spare cars. They earn while you drive, wages come out of what they bring in, and driving the car yourself simply ends the trip. Has its own switch. Not tried in the game yet.
- Documents: `docs/FEATURES.md`, `docs/INSTALL.md`, and this changelog split into versions.

## [0.14.0] - 2026-12-16

### Added
- Rivals: four drivers text you in Messages when they beat your time in a time trial, at most once every four hours. Beat them back for an answer and a little money. Needs Time Trials and has its own switch. Not tried in the game yet.
- Cargo package: one part now holds every load in every place of the MX-5 NA, the trunk and split loads included. Made with `tools/make_cargo_all.py`. Not tried in the game yet.

## [0.13.0] - 2026-12-16

### Added
- Time trials: 12 timed routes on the phone with bronze, silver and gold times for each car class. A medal pays once per route and class, and each car keeps its best time. Not driven in the game yet.
- Build names in the game: ACE's own car lists show the name of the build behind each car, so copies of a car can be told apart. Needs KS Workshop 0.3.0 and has its own switch. Not tried in the game yet.

## [0.12.0] - 2026-12-16

### Added
- LOAD CARGO: one press of LOAD CARGO (EIFELRP) at the pickup puts the job's load in your car in the game, where the phone says it is, together with its weight. It moves along when you move it on the phone. Single player free roam, MX-5 NA. Needs the cargo package and the KS Cargo in-game app (in `ingame/`, not installed). Not tried in the game yet.
- The cargo rides in a car of its own, a copy of the MX-5 NA. No file of the game is replaced, and for EifelRP it counts as the MX-5 you own.
- Car Sounds: tells the KS Car Sounds mod what is on board, who the passenger is and how worn and damaged the car is. Cargo sounds then play by themselves; the mod doesn't have sounds for the rest yet. The switch only shows when the mod is installed. Not tried in the game yet.

## [0.11.0] - 2026-12-16

### Added
- Job extras: courier jobs pay more for big, heavy or delicate loads and bendy roads. About one job in four has a requirement, such as no new damage or a time limit, that pays 20 to 50% more. Missing it only loses that extra.
- Filters on Courier, Rides and NurbTaxi: choose distance, cargo, size, guest, pay and more, and sort the list. New jobs are picked with your filter in mind.

## [0.10.0] - 2026-12-16

### Added
- Cargo models in small, medium and large: 115 simple objects of our own at their real size. A size is a different thing to carry, not the same thing scaled.
- A test package with five objects in one part, picked with a game key. This way of picking worked in the game.

## [0.9.0] - 2026-12-16

### Added
- Measured storage: the seats of each car, and the trunks that have something under the lid, are measured in the game's own car models.
- The courier board shows a few jobs that are too big for your car, with the reason and which of your cars can do them. Four jobs on the board always fit.
- Tap a place on the car drawing to move the load there.
- The first 40 cargo objects, and cargo that appears without changing the car. A test box worked in the game, and the car kept its damage and fuel.
- A warning on the phone when a cargo package is installed and you are about to go online.

## [0.8.0] - 2026-12-16

### Added
- Tips: point at any button, switch or number to read what it does. On a touch screen press ? first, then tap. Switch them off in Settings.

## [0.7.0] - 2026-12-16

### Added
- Real weight: in single player free roam, cargo and passengers make the car heavier, up to 100 kg. Needs the KS Weight in-game app (in `ingame/`, not installed).
- The phone shows what the car weighs, read from its wheels at every stop.

## [0.6.0] - 2026-12-16

### Added
- Running costs: insurance that follows your driving and pays most of a big repair, and garage rent from the third car on, billed per 25 miles driven. Car loans at the dealer with instalments and early payoff. Both are in EifelBank's new Bills tab and each has its own switch.
- Car deliveries: take a customer's car from a garage to its owner. Damage done on the way comes out of the pay.
- Night work from 22:00 to 06:00 game time: jobs and rides pay 25% more, and unmarked packages pay half as much again if they arrive in time.

## [0.5.0] - 2026-12-16

### Added
- Real Phone: pair your own phone with a QR code and use EifelRP there over home Wi-Fi, in portrait or landscape. Off by default, on its own port 18777.
- Car pictures, and a 3D car in the Shop that shows the parts you try on. Both are made on your PC from your own game.
- `tools/weigh_car.py` weighs the car from the load on its wheels.

### Changed
- All screens and the in-game map now share one route, held by the server.
- `--lan` no longer opens EifelRP to every device on the network. Phones have to be paired, and websites can't call the server.

### Fixed
- A console that can't show an arrow no longer stops the telemetry loop.

## [0.4.0] - 2026-12-16

### Added
- Cargo space: every car has its own room and the load is placed by size.
- Loads use more gas, billed as its own line at the next pump stop.

### Fixed
- Demo mode never writes to files the game reads.

## [0.3.0] - 2026-12-16

The starting point: the original EifelRP 0.2.0 with these additions.

### Added
- Imperial units and a dollar sign, switchable to metric and euro in Settings, with GPS voice clips for feet and miles. Imperial and dollar are the defaults.
- Ctrl + drag moves the phone from anywhere on it.
- The phone's route also shows on EvoNav's in-game map when the KS EvoNav app is installed.
- License points now count: 8 points suspends rides and NurbTaxi until clean miles or a course clear them.
- Oil, tires and brakes wear per car and can be serviced at a garage or by a mobile mechanic.
- Used car market with inspections, hidden faults and haggling.
- Shop tab: parts fitted in ACE, a parts shop at the map's garages, and builds saved under a name.
- KS Workshop in-game app (in `ingame/`, not installed): fits saved builds in ACE's paint shop.

---

From here down is the changelog of the original EifelRP.

## [0.2.0] - 2026-12-15

### Added
- **GPS Voice (beta) — Turn-by-Turn Navigation:** Offline spoken navigation powered by bundled natural **Female** and **Male** neural voice packs (Apache 2.0 Kokoro-82M OGG audio, zero extra downloads), speed-scaled turn & roundabout callouts, chained turns, recalculating alerts, and arrival announcements.
- **EifelOS Modern 3D Sat-Nav Maps (Everywhere):** The entire Maps app now uses the unified modern 3D driving sat-nav look across Free Roam cruising, custom waypoints, Courier, Passenger Rides, Special Quests, NurbTaxi, and Nordschleife BTG / Exam laps — with an edge-to-edge tilted 3D perspective camera behind a custom rear-angled GT coupe avatar, outlined indigo-violet route ribbon, top pine-emerald turn card with original SVG arrows and an attached `"Then"` follow-up maneuver pill (switching automatically to a crimson Nordschleife section & stopwatch card during active NurbTaxi / Exam / BTG Quest runs), floating right-rail circular controls (live rotating compass, Places/Gas search, 1-tap voice mute, World/Satellite toggle, and Full Route Overview toggle), and a contextual bottom Trip Dock.
- **Click-and-Drag Phone Repositioning:** Grab and drag the phone's top status bar (or outer bezel) anywhere across your screen or multi-monitor setup to place it wherever it best fits your HUD; your exact relative position is saved automatically (`Custom (Dragged)` in Settings, with 1-click preset reset via **Screen Anchor**).
- **Independent Text Size Slider (`85%` – `145%`):** Added a live **Text Size** slider right under **Phone Scale** in Settings so you can make every phone screen, turn banner, and map POI/camera label much larger and easier to read from across a sim rig without enlarging the phone overlay window.
- **FM Radio Auto-Ducking & Voice Settings:** FM Radio automatically ducks to 25% while GPS voice speaks and restores cleanly afterward; added `GPS Voice (beta)` toggle, `GPS Voice Style` (`Female` / `Male` with live preview), and `GPS Voice Volume` slider in Settings (automatically silenced during timed Nordschleife / NurbTaxi laps and when Alt-Tabbed).
- Displayed the current EifelRP version number (`v0.2.0`) in the launcher console banner, terminal window title, and `/api/health` endpoint.

### Changed
- **Smarter Default Hotkeys & Screen Position (Fresh Installs):** Changed the default Show/Hide hotkey from `F9` (which opens ACE's Walking Mode) to **`F10`**, moved the Mouse/Drive toggle default to **`ALT+M`**, and set the default `Auto` screen anchor to **Bottom-Left** (still clamping to the center monitor on triples) so the phone doesn't cover ACE's default bottom-right speedometer/HUD cluster. Existing users keep their saved Settings and can change both anytime in the Settings app.
- Simplified **Speed-Trap Sound** in Settings by removing the separate `Sound Alerts` row and `OEM Gong` — `Speed-Trap Sound` now cleanly cycles between `Radar Detector`, `Police Siren`, and `Off`.
- Strictly enforced legal European counter-clockwise circulation (`50×` reverse penalty on all ring edges & internal chords) on all detected Eifel roundabouts, added the unmapped Nordschleife Touristenfahrten parking lot access driveway spine + off-road start-snap guard (preventing parking-lot exits from snapping onto B258 East and calling `"1st exit"`), and suppressed roundabout entry/exit flare callouts.
- Improved street-turn detection & forward-facing departure routing: EifelRP now honors your car's exact chassis heading even while parked (`0 km/h`) and blocks fake mid-road 180° backtracks so pinning a destination behind you routes **forward** around nearby roundabouts/streets (and clearly shows **`Make a U-turn`** in the top banner whenever a true U-turn is required), plus `≥ 34°` junction turns, short-span angle checks, and loop-safe route ribbon tracking on cloverleafs.

### Fixed
- **Automatic Port Fallback (`WinError 10013` / `10048`):** If Windows (Hyper-V / WSL) reserves port `8765` or another app is using it, EifelRP now automatically falls back across `18765 → 28765 → 38765 → OS-assigned free port`, passes the live bound port straight to the phone overlay & browser URLs, and prints the true bound port after startup.
- **3D Map Dragging Persistence:** Dragging/panning around with the mouse (or toggling Car-Up / North-Up) now stays smoothly in **3D Drive View** instead of snapping back to 2D — 3D view only switches to flat 2D when tapping **Show Full Route Overview**.
- **Touristenfahrten Teleport Guard:** Teleporting to Touristenfahrten no longer falsely arms a Nordschleife BTG track overlay — Nordschleife track GPS navigation now appears only during an active NurbTaxi run, paid License Exam, or BTG Special Quest.

---

## [0.1.1] - 2026-12-14

### Fixed
- Fixed a startup issue where `start_eifelrp.bat` and `start_browser_only.bat` could show garbled command errors (such as `'ocal'` or `'/d' is not recognized`) on certain Windows region/language settings.
- Fixed Python detection on Windows 10/11 when the Microsoft Store Python alias interferes or Python isn't first on `PATH` — the launchers now automatically find your installed Python 3.10+ instead of failing with a "Python was not found" error.

### Added
- Added quick **Updating & Uninstalling** instructions to `README.md`.

---

## [0.1.0] - 2026-12-13

Initial public release of **EifelRP** — a free, open-source, strictly read-only external smartphone overlay (`EifelOS`) and career RP companion for **Assetto Corsa EVO 0.10 Eifel Free Roam**.

### Added
- **Pull-Up Smartphone Overlay (`EifelOS`):** Frameless Edge WebView2 overlay supporting Fullscreen, Borderless, Windowed, and Triple-Screen setups; activates only in Eifel Free Roam and auto-hides on Alt+Tab, menus, replays, and other modes.
- **Customization & QoL:** Auto-Mouse on Open (`ON` by default), live **Phone Scale** & **Opacity** sliders, 16-key in-app **Keybind Picker** (`F9` / `F10` defaults plus `ALT+P` / `ALT+M` / `ALT+O`), **Sound Alerts** toggle, 3 selectable Web Audio **Speed-Trap Sounds** (*Radar Detector*, *OEM Gong*, *Police Siren*) with an independent **Alert Volume** slider, **Quick-Start Checklist**, **Driver Profile** with 6 sequential career ranks, and optional `--lan` real-phone mode.
- **Live GPS Maps & Routing:** ACE-styled OpenFreeMap World Map + 20 cm LVermGeo Rheinland-Pfalz DOP20 Satellite imagery (`dl-de/by-2-0`), auto-follow (`Car ↑` / `North ↑`), manual pan + **Re-center**, bridge/underpass-aware road routing, right-click waypoints, and 27 pre-mapped Eifel POIs.
- **EifelBank Economy:** Persistent SQLite save starting at €5,000, progressive speed-camera fines & license points with a 4-second braking grace window (suppressed on the Nordschleife), per-click gas station pump billing, Garage & `Esc → Car Reset` repair billing, detailed receipts, and Income/Expense Summary.
- **Zero-to-Hero Dealership & Virtual Garage:** 61 Assetto Corsa EVO vehicles across 5 tiers (7 Tier-1 starters, payout multipliers up to `2.0×`), spec cards with editable Performance Index, per-car km/ticket stats, and 70% trade-in resale.
- **Courier & Passenger Rides:** Short/Mid/Long/Express deliveries with escalating **Clean-Driving Streak** bonuses (`+5%` per consecutive clean finish up to `+25%`), plus Chill Scenic, Business VIP, and Thrill Seeker passenger rides with live satisfaction meters, off-road/wrong-way reactions, and a 20-minute in-game refresh cooldown.
- **Nordschleife BTG License & NurbTaxi:** €40/lap Touristenfahrten toll-gate exam (3 clean BTG laps with live German corner callouts) unlocking high-payout **NurbTaxi** runs (*Tourist Co-Drive*, *Trackday Hotlap*, and strict *VIP Pro Lap*).
- **Messages & 8 Special Quests:** Milestone-triggered texts from 4 Eifel contacts unlocking 8 one-off quests across the Eifel and Nordschleife.
- **EifelOS FM Radio:** 11 regional Eifel/Nürburgring FM presets (including Radio Nürburgring 87.7 FM), GPS Local Station Discovery & city/ZIP search (Radio Browser + Photon/Nominatim), custom `https://` streams, Home screen mini-player with separate volume slider, and toggleable auto-pause outside Free Roam.
