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
| 7 | **Cargo space.** Each car has seat, back seat and trunk room. The load is placed by size, and big jobs need a bigger car. | Built, try it. Looked at on the phone page in demo mode only, not while driving in the game. **New:** loads come in up to three sizes. The board has four jobs that fit your car and up to two that don't, with what is missing and which of your cars can do it. On an active job you tap a place on the car drawing to put the load there. The seats are measured in the game's own car models (`tools/measure_room.py`). Trunks mostly are not: in most cars there is nothing under the lid, so those keep the published figure or an estimate |
| 8 | **Cargo you can see** on the seat, in the back or in the trunk. | Offline only, by swapping between saved cars. **The test box works in the game** on 2026-12-16: it was in the MX-5's parts list and on the passenger seat. Building now: simple objects for each kind of cargo, tied to the job and to the real weight (5). **Swapping to another saved car works on the road** too (NSX-R, same day): same spot, engine running, in about 0.1 seconds. Not tried yet: driving with the box (`research/cargo_visible.md`). **Kevin wants damage to stay visible.** A swap to a saved copy loses it, which is fine for the first version only. Kevin approved the first 40 objects on 2026-12-16. Next: small, medium and large versions as different models, and items in the trunk and behind the seats, where the phone says they are. Later: EifelRP leaves a small note saying which item is on board and where, so KS Car Sounds can play its cargo sounds. The item keys in `backend/cargo_items.py` are the ones its sound list uses, so never rename them. **Cargo without a swap works in the game** (2026-12-16): a hidden box appeared on the MX-5's seat at the press of a button, and the dent and the fuel stayed (`research/cargo_without_swap.md`). This replaces the swap. Open: choosing between many objects on the road, and other cars. The plan for many objects: one fitted part holds them all, a game key picks one while it is hidden, and the switch shows it. **The test with five objects worked** on 2026-12-16: the key pressed as often as the app said brought up the right one, and it stayed on the seat while driving, with a dent, after a teleport and after the garage. Changing to another car and back starts over with nothing shown. **Built, not tried in the game yet:** one press of LOAD CARGO (EIFELRP) at the pickup picks the right object, shows it where the phone says and adds the real weight; UNLOAD CARGO takes both away. EifelRP keeps count and presses the game's key by itself. Kevin approved that on 2026-12-16, with these limits: single player, standing still, game in front, only the Optional Animation keys, only while the cargo is hidden. The switch "Cargo Key" turns it off. |
| 31 | **Single player to online without fuss.** Cargo objects never get in the way of joining a server. Needs 8. | Planned, Kevin asked on 2026-12-16. Servers compare the files of cars, and our package changes the MX-5's. Kevin joined a server that day with the in-game apps and the map mod installed, before there was a cargo package, so those are no problem. First choice, and Kevin's decision if it works: the cargo rides in a car of its own, so the game's MX-5 stays untouched and nothing has to be moved. Second choice: a switch in EifelRP that moves the package out or back while the game is closed and starts the game again. EifelRP never gets around a server's check |
| 26 | **Pay that fits the job.** Big, heavy, delicate and difficult loads pay more, and some jobs have a requirement (fragile, not a scratch, discreet, on time, right place in the car) that pays extra when you keep it. Missing one never costs normal pay. | Built, try it. Looked at on the phone page in demo mode only. Checked with 12,480 made-up jobs on the real roads: jobs pay about 19 to 22% more on average, 16% for the SF-25, which only takes small loads. Hills don't count, the road map has no heights. **Not tried while driving:** whether the limit for Fragile (0.85 g, held for half a second) feels fair |
| 27 | **Filters for jobs.** Courier, Rides and NurbTaxi can be searched by distance, kind of cargo or ride, size, pay and more. The board looks for jobs that match instead of only hiding the others. | Built, try it. Looked at on the phone page in demo mode only, at 360 px and in real-phone layout. Courier looks for new jobs at once; rides and NurbTaxi use the filter when their waiting time is over |
| 25 | **Hide the cargo copies.** The game's car lists show only the cars the player made, not the copies that cargo needs. The copies follow along when the player changes parts or paint. Needs 8, and only if cargo needs copies at all. | Planned. Looks possible: every car on the game's pages carries its own ID. Not tried Probably not needed any more: cargo can appear without copies (8). |
| 9 | **License points that matter.** 8 points suspends rides and NurbTaxi. Clean miles or a course clear them. | Built, try it |
| 10 | **Wear and servicing.** Oil, tires and brakes wear per car. | Built, try it |
| 11 | **Used car market** with hidden faults, inspections and haggling. | Built, try it |
| 12 | **Build names in EVO's own garage list.** | Built, **not tried in the game yet**. KS Workshop 0.3.0 has to be installed again for it. Behind the car's name stands the build that is on it now, or else the name you gave the car. Two copies of a car are told apart by the game's own ID. When that isn't certain no name is shown; driving that copy once and leaving the session settles it (`research/free_roam_customizing.md`) |
| 13 | **Car delivery.** Drive a customer's car. Damage comes out of the pay. | Built, try it |
| 14 | **Night work.** Late jobs pay more. Some are unmarked packages with a strict time limit. | Built, try it |
| 15 | **Street time trials** with bronze, silver and gold times. | Built, **not driven in the game yet**. 12 routes in a Trials app on the phone. Medal times are computed, and only driving can tell whether they are fair. How it works: below |
| 16 | **Rivals who text** when they beat your time. Needs 15. | Built, try it |
| 17 | **Running costs.** One bill per 25 miles driven: insurance that rises with tickets and crashes and pays most of a big repair, and rent from the third car on. | Built, try it |
| 18 | **Car loans.** Finance a dealer car: 30% or more down, 8, 16 or 24 instalments, early payoff. | Built, try it |
| 19 | **Your own company.** Hire drivers who earn while you drive. | Built, try it. How it works: below |
| 28 | **Cargo that shifts.** Objects slide and tip with braking and cornering, and a load that is thrown around gets damaged and pays less. Needs 8. Kevin's idea, 2026-12-16. | Later. The game has animations that follow g-force, so it looks possible. Not tried. The Fragile requirement (26) already measures g-force |
| 32 | **Works together with KS Car Sounds.** EifelRP tells Kevin's sound mod what is on board, who the passenger is, and how worn and damaged the car is, so its sounds fit and get louder with damage. | Built, try it. **Not tried in the game yet.** Cargo: the mod's own reader (1.6.0), run in a copy, understands the note, and it has a sound for every object. Passenger and car are sent, but the mod has no sounds for them yet, so nothing gets louder with damage until they are made. What it needs for that is in `research/docs_for_car_sounds.md`. **Not checked:** which damage zone is rear, left and right (front is). EifelRP never changes the mod's files, it only writes `on_board.json` there |
| 24 | **Accessories.** Things on the rearview mirror, on the air vents and on the dash, and perhaps a small GPS that works. Same technique as 8. | Planned. Still things look possible, because the cargo box works. Swinging and a working GPS screen are not looked into yet The game has animations that follow g-force and speed, so a hanger that swings looks possible. Not tried. |
| 23 | **Car mods for work.** Pickups, vans, semis and the like, with jobs and cargo room to match. | Much later, after everything above. Kevin's plan: use existing EVO mods, or convert AC1 mods with EvoForge. Not looked into yet |
| 30 | **Places beyond the invisible walls.** Use the existing mod that removes the walls, and let jobs, rides and the map lead there. Gets EifelRP ready for the areas future game updates open up. | Later, before the new look (29). Kevin, 2026-12-16. Not looked into yet. To find out: which mod and whether its author allows including it, what it changes, whether there are roads and ground out there, whether our road map covers them, and what servers say about it. Without the mod, EifelRP must never send anyone there |
| 29 | **A new look for the whole app.** A design of its own that doesn't look AI-made: phone, dashboard and in-game windows. | The very last step, the polish phase, once the features are done. Kevin, 2026-12-16 |

"Built" means it passed tests outside the game. The State column says what was also tried in the game.

## Rules for every feature

- Each one has its own switch in the phone's Settings.
- Nothing is charged without a notification or a button press.
- Courier jobs always stay open, so no rule can end a career.
- Old saves open without changes, and the original EifelRP can still open a save made here.
- Only one copy of EifelRP runs at a time. The live folder and this one each have their own career save.

## How time trials work (15)

- **Routes.** 12 fixed routes, 2.4 to 7.3 miles, between places on the map and on the roads the courier jobs use. Your own pins don't move them.
- **A run.** Stop at the start place and drive off. The clock starts at a line 120 m into the route, so everyone gets the same run-up, and stops at a line 120 m before the end. In between there is a checkpoint every 100 m, 30 m to each side, to be passed in order. A shortcut therefore never counts.
- **What ends it.** More than 120 m off the route, a teleport, a reset or repaired car, another car, leaving free roam, or taking a job. A pause stops the clock, except online, where the car rolls on. Speed cameras fine you as always.
- **Medal times.** For each class a simulated reference car accelerates, corners and brakes along the road map and slows down for the cameras. Gold is 15% slower than that, silver 28%, bronze 45%. The numbers are at the top of `backend/time_trials.py`, and `python tools/time_trials.py` prints every time.
- **Money.** Gold pays 30% of a courier job over the same road, silver 20%, bronze 10%, times the class's pay multiplier. It pays once per route and class, and a better medal pays the difference.
- **For rivals (16).** `time_trials` in the `meta` table holds under `best` the fastest time per route and car, with class, medal and date.
- **Checked outside the game.** 180 simulated runs (12 routes, 5 classes, 3 medals) gave the right medal, time and pay; the best paid minute is 90% of courier work. On the two routes between Barweiler and Meuspath, Kevin's own recorded driving crosses every checkpoint. 20 stretches he drove without racing would have been 4 silver, 7 bronze and no gold by the starter times.
- **Not known.** Whether the roads from Breidscheid and Adenau to Meuspath exist in the game as on the map, because he hasn't driven them yet. EvoNav's in-game map finds its own way to the finish, so follow the phone.

## How the rivals work (16)

- **Who.** Tobi (student), Jonas (baker), Sofie (mechanic) and Renate (retired rally co-driver), in the Messages app. They show up there with their first text. Own switch, **Rivals**; it needs Time Trials.
- **Their time.** A rival answers your best time on a route and in a class you own a car of, half an hour later at the earliest: 0.3 to 2.5% faster, depending on who it is, but never closer than 5% to that class's reference car. If that leaves no room, your time stands. The medal times play no part, so they can be changed freely.
- **How often.** One new challenge every four hours, three open at once, and only after two minutes of free driving without a job, quest, time trial or Nordschleife lap.
- **Beating them.** Finish that route in the same class with a better time, in any car. They text back, and the first win per route and class pays 3% of what a courier job over the route pays. Nothing is ever charged.
- **In the save.** `rivals` in the `meta` table holds the open challenges, the texts and what was paid. The message table isn't used, because the original EifelRP would count texts as unread that it can't show.
- **Checked outside the game.** Tests for the rules, and a challenge, a run and the answer in demo mode at 360 px. **Not tried in the game.** The margins and the four hours are guesses, and the reference times behind the 5% haven't been driven.

## How your own company works (19)

- **Opening it.** €45,000 earned with jobs and 20 jobs done, the numbers of the rank Green Hell Pro, and €10,000 to found it. Own switch, **Your Company**.
- **Drivers.** Four made-up people, up to three out at the same time. Each has a skill, which sets how much they bring in, and a wage per working day. You send one out with a car of yours that you aren't driving. They work until you call them back.
- **A working day is 25 miles that you drive**, like the insurance bill. Parked, paused, in a menu or with EifelRP closed, nobody earns anything.
- **Money.** A day brings in €400 times the skill times the car class's pay multiplier, after gas and insurance. The wage comes off that before anything is paid out, so payday can only add money. One notification per payday. Nothing is ever charged except the founding price, by button.
- **The car.** A driver drives half the distance you do, and that wears the car by the normal rules. As soon as a part is due, they bring the car back. A car that is out can't be sold.
- **If you need the car.** Just drive it. The trip ends, the driver is paid up to there, and you can take jobs with it at once. The same happens when the bank takes a financed car back. The cargo copy of the MX-5 is the same car.
- **Switched off.** Everyone is paid and comes home, all cars are free, and the company is still yours when you switch it on again.
- **In the save.** `company` in the `meta` table. Payments are booked as their own kind, so they don't raise what the bank lends or count as your jobs. They do count as money earned for your driver rank.
- **The sums.** Per 25 miles, against the base pay of courier jobs in the same class: the three best drivers together bring 17% with starter cars up to 24% with GT cars, or 15 to 17% after wear. The extreme case, three GT cars out while you drive a starter car, is 49% before wear. Extra cars also cost garage rent as usual. `python tests/test_company.py --sums` prints the table. All numbers are at the top of `backend/company.py`.
- **Checked outside the game.** Tests for every money rule, and founding, sending, payday, taking the car yourself and switching off in demo mode, the pages at 360 px. A copy of a save with a company opened with the original's own code, which also sold the car that was out; the trip then ended here. **Not tried in the game.** All prices and wages are guesses. Not known: whether the game shows a car as driven while you only look at it in its garage. The trip ends only once that car has moved.

## Limits found so far

- EifelRP can't add traffic itself. EVO has its own traffic setting for free roam servers.
- Wear costs money but does not change how the car drives.
- A build remembers its paint, but fitting it doesn't repaint the car yet.
- The extra gas for a load is the real-world figure (0.3 L per 100 kg and 100 km), so it is a few cents per trip. One number in `backend/cargo.py` changes it.
- Cargo room: trunks have the published figure for 33 catalog cars. Seats and some trunks are measured in the game's models. What is left is an estimate, marked with ~ on the phone. Where both exist, the measured trunk is often much smaller than the published one (E30: 232 and 420 L), because the models are shallow; the published one counts.
- The length of long loads (banner rolls, splitter, slicks) is our own estimate. So is the length of a trunk with nothing under its lid.
- Moving a load changes where it is shown, not how the car drives: the game spreads the extra weight over the whole body.
- A filter for the least pay only sorts, it never gets better jobs. At most two courier jobs on a board have a requirement, also when you look for them. NurbTaxi can't be sorted by distance: every guest drives the same lap.
- What a load pays extra and which requirements it can have is one table, `KINDS` in `backend/job_extras.py`. Extras stop at 150% of the base pay.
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
