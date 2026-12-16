# EifelRP career roadmap

Working folder: `EifelRP_MyChanges`. The live `EifelRP` folder only changes when Kevin says so.

**To change the priority, reorder the rows.** The number is the feature's name and stays with it. Work goes from top to bottom.

| # | Feature | State |
|---|---|---|
| 1 | **Named car builds.** Save the parts, wheels and paint on a car under a name, and see what differs from the car now. | Built, try it |
| 2 | **Fit a build in one press** inside EVO's paint shop. | Built, checked against the game's code, needs its first in-game test: `research/first_game_test.md` |
| 3 | **Parts shop at the map's garages.** Real parts for each car. Each garage has a specialty at 15% off. Parts fitted without buying show up as a bill. | Built, needs 2 installed |
| 20 | **Car pictures.** Each car has a picture in the app, and the parts you pick show up on it while you modify it. | Built, try it. Looked at in a browser, not yet in the in-game phone |
| 21 | **Use your real phone.** Open EifelRP on your own phone: take jobs, set routes and do everything else there, and see it in the game. Off until you switch it on in Settings; how to try it: `research/real_phone.md`. | Built, needs its first test on a real phone and in the game |
| 4 | **Customize from the free roam garage**, without going back to the menus. | Looks blocked: the game ignores part changes outside its paint shop. Changing to another saved car works. One short test left (`research/free_roam_customizing.md`) |
| 5 | **Real weight.** Cargo and passengers make the car heavier in the physics. | Looks possible in single player only, up to 100 kg. Test app ready, not tried in the game (`research/real_weight.md`) |
| 6 | **Loads use more gas.** The extra gas for the weight on board is its own line on the next pump bill. | Built, try it. The real tank depends on 5 |
| 7 | **Cargo space.** Each car has seat, back seat and trunk room. The load is placed by size, and big jobs need a bigger car. | Built, try it |
| 8 | **Cargo you can see** on the seat, in the back or in the trunk. | Looks possible, offline only, by swapping between two saved cars at a garage. Test box ready, not tried in the game (`research/cargo_visible.md`) |
| 9 | **License points that matter.** 8 points suspends rides and NurbTaxi. Clean miles or a course clear them. | Built, try it |
| 10 | **Wear and servicing.** Oil, tires and brakes wear per car. | Built, try it |
| 11 | **Used car market** with hidden faults, inspections and haggling. | Built, try it |
| 12 | **Build names in EVO's own garage list.** | Planned |
| 13 | **Car delivery.** Drive a customer's car. Damage comes out of the pay. | Planned |
| 14 | **Night work.** Late jobs pay more. Some are unmarked packages with a strict time limit. | Planned |
| 15 | **Street time trials** with bronze, silver and gold times. | Planned |
| 16 | **Rivals who text** when they beat your time. Needs 15. | Planned |
| 17 | **Running costs.** Insurance that rises with tickets and crashes, and garage rent. | Planned |
| 18 | **Car loans.** | Planned |
| 19 | **Your own company.** Hire drivers who earn while you drive. | Planned |

"Built" means it passed tests outside the game. Nothing here has run in the game yet.

## Rules for every feature

- Each one has its own switch in the phone's Settings.
- Nothing is charged without a notification or a button press.
- Courier jobs always stay open, so no rule can end a career.
- Old saves open without changes, and the original EifelRP can still open a save made here.
- Only one copy of EifelRP runs at a time. The live folder and this one each have their own career save.

## Limits found so far

- EifelRP can't add traffic itself. EVO has its own traffic setting for free roam servers.
- Wear costs money but does not change how the car drives.
- A build remembers its paint, but fitting it doesn't repaint the car yet.
- The extra gas for a load is the real-world figure (0.3 L per 100 kg and 100 km), so it is a few cents per trip. One number in `backend/cargo.py` changes it.
- Cargo room is a published figure for 33 cars, at least for one trunk. Seats, race cars and the rest are estimates, marked in `backend/cargo.py` and with ~ on the phone.
- Big jobs need a bigger car but pay the same as small ones.
- Real weight (5) and cargo you can see (8) are for single player. On other people's servers a load only counts for pay and gas.
- The `W:` number in the game's log is fixed, so it can't prove a weight change. `tools/weigh_car.py` reads the real weight off the wheels.
- Parts already on a car when EifelRP first sees it are free.
