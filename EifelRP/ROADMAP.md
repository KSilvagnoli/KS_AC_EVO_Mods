# EifelRP career roadmap

Working folder: `EifelRP_MyChanges`. The live `EifelRP` folder only changes when Kevin says so.

**To change the priority, reorder the rows.** The number is the feature's name and stays with it. Work goes from top to bottom.

| # | Feature | State |
|---|---|---|
| 1 | **Named car builds.** Save the parts, wheels and paint on a car under a name, and see what differs from the car now. | Built, try it |
| 2 | **Fit a build in one press** inside EVO's paint shop. | **Works in the game** (2026-12-16, MX-5): a saved build went on in one press and stayed after Apply. Other cars not tried yet |
| 3 | **Parts shop at the map's garages.** Real parts for each car. Each garage has a specialty at 15% off. Parts fitted without buying show up as a bill. | Built, try it. The part list from the paint shop app came through in the game on 2026-12-16; buying a part not tried yet |
| 20 | **Car pictures.** Each car has a picture in the app, and the parts you pick show up on it while you modify it. | Built, try it. Looked at in a browser, not yet in the in-game phone |
| 21 | **Use your real phone.** Open EifelRP on your own phone: take jobs, set routes and do everything else there, and see it in the game. Off until you switch it on in Settings; how to try it: `research/real_phone.md`. | Built. **A real Android phone paired and connected** on 2026-12-16. Not confirmed yet: a job or route from the phone showing up in the game |
| 22 | **Tips on everything.** A short plain-English explanation of what each button, switch and number does. | Built, try it. Point with the mouse, or press ? and tap. Looked at in a browser; **not checked yet:** the phone window in the game and a real phone |
| 4 | **Customize from the free roam garage**, without going back to the menus. | Not possible in 0.10.1. Tested in the game on 2026-12-16: no answer in the garage or while driving. Changing to another saved car works (`research/free_roam_customizing.md`) |
| 5 | **Real weight.** Cargo and passengers make the car heavier in the physics. | Built, try it. Single player only, up to 100 kg. **Checked in the game** on 2026-12-16 with a test button in the garage: asking for 80 kg made the car about 75 kg heavier, and it came off again. The phone shows what the car weighs at every stop (not seen in the game yet). The real app sent 1 kg and took it off again from the driving page the same day. **Not checked yet:** a heavy load with the real app, and the garage with a load (`research/real_weight.md`) |
| 6 | **Loads use more gas.** The extra gas for the weight on board is its own line on the next pump bill. | Built, try it. The real tank depends on 5 |
| 7 | **Cargo space.** Each car has seat, back seat and trunk room. The load is placed by size, and big jobs need a bigger car. | Built, try it |
| 8 | **Cargo you can see** on the seat, in the back or in the trunk. | Offline only, by swapping between saved cars at a garage. **The test box works in the game** on 2026-12-16: it was in the MX-5's parts list and on the passenger seat. Building now: simple objects for each kind of cargo, tied to the job and to the real weight (5). Not tried yet: driving with it and swapping saved cars (`research/cargo_visible.md`) |
| 9 | **License points that matter.** 8 points suspends rides and NurbTaxi. Clean miles or a course clear them. | Built, try it |
| 10 | **Wear and servicing.** Oil, tires and brakes wear per car. | Built, try it |
| 11 | **Used car market** with hidden faults, inspections and haggling. | Built, try it |
| 12 | **Build names in EVO's own garage list.** | Planned |
| 13 | **Car delivery.** Drive a customer's car. Damage comes out of the pay. | Built, try it |
| 14 | **Night work.** Late jobs pay more. Some are unmarked packages with a strict time limit. | Built, try it |
| 15 | **Street time trials** with bronze, silver and gold times. | Planned |
| 16 | **Rivals who text** when they beat your time. Needs 15. | Planned |
| 17 | **Running costs.** One bill per 25 miles driven: insurance that rises with tickets and crashes and pays most of a big repair, and rent from the third car on. | Built, try it |
| 18 | **Car loans.** Finance a dealer car: 30% or more down, 8, 16 or 24 instalments, early payoff. | Built, try it |
| 19 | **Your own company.** Hire drivers who earn while you drive. | Planned |

"Built" means it passed tests outside the game. The State column says what was also tried in the game.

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
- Insurance, rent and loans count live miles only. Automatic charges always leave $500, an open bill never grows, and a loan never costs more than the total you signed. All numbers are at the top of `backend/money.py`.
- Repairs cost at most 1,200 for any car, so insurance on an expensive car is mostly a cost.
- Switching loans off stops new ones. An open loan runs on until it is paid off or the car is sold. Loans are for dealer cars, not used or imported ones.
- Parts already on a car when EifelRP first sees it are free.
- EifelRP can't put you in a customer's car or see which cars you have in EVO. You change to it in the game's garage, and "Don't have it" on the phone hides that model.
- A customer's car is told by its model only. Any car of that model continues the delivery, with the damage so far still counted.
- The time limit of an unmarked package stands still while the game is paused or you sit in a car you don't own.
- Night follows the game's clock, so setting the time in EVO to night also gives the night rate.
