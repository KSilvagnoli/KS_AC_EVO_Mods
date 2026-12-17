# What this version adds

Everything here comes on top of the original [EifelRP 0.2.0 by stralec](https://github.com/stralec/EifelRP). The numbers were read in the code of version 0.15.2.

**How to read it**

- **Switch:** the name in the phone's Settings. Career switches are ON at first, unless it says otherwise. Switched off, that part of the career is gone and the rest goes on.
- **Needs:** "nothing extra" means EifelRP alone is enough. In-game apps and the cargo package are explained in [INSTALL.md](INSTALL.md).
- **State:** what was really tried in the game, by 2026-12-16. "Outside the game" means tests, and in most cases a look at the pages in a browser.
- Amounts are written in euros. The game and the save use metric numbers; the phone shows miles and dollars unless you change that.

**Short overview**

| Feature | Since | Needs | Tried in the game? |
|---|---|---|---|
| [Units and currency sign](#units-and-currency-sign) | 0.3.0 | nothing extra | No record of a test |
| [Ctrl + drag](#ctrl--drag) | 0.3.0 | nothing extra | No record of a test |
| [Route on the in-game map](#route-on-the-in-game-map) | 0.3.0 | KS EvoNav | No record of a test |
| [License points](#license-points) | 0.3.0 | nothing extra | No |
| [Wear and servicing](#wear-and-servicing) | 0.3.0 | nothing extra | No |
| [Used car market](#used-car-market) | 0.3.0 | nothing extra | No |
| [Builds and fitting them](#builds-and-fitting-them) | 0.3.0 | KS Workshop for fitting | **Yes**, on the MX-5 |
| [Parts shop](#parts-shop) | 0.3.0 | KS Workshop for the part list | Partly |
| [Cargo space](#cargo-space) | 0.4.0, 0.9.0 | nothing extra | No |
| [Loads use more gas](#loads-use-more-gas) | 0.4.0 | nothing extra | No |
| [Car pictures and 3D car](#car-pictures-and-3d-car) | 0.5.0 | the game on this PC | No |
| [Real phone](#real-phone) | 0.5.0 | home Wi-Fi | Partly |
| [Insurance and garage rent](#insurance-and-garage-rent) | 0.6.0 | nothing extra | No |
| [Car loans](#car-loans) | 0.6.0 | nothing extra | No |
| [Car delivery](#car-delivery) | 0.6.0 | nothing extra | No |
| [Night work](#night-work) | 0.6.0 | nothing extra | No |
| [Real weight](#real-weight) | 0.7.0 | KS Weight, single player | Partly |
| [Tips](#tips) | 0.8.0 | nothing extra | No |
| [Cargo you can see](#cargo-you-can-see) | 0.9.0 to 0.14.0 | KS Cargo, cargo package, single player, MX-5 NA | Partly: test versions yes. With the real one the car list opens, the loads were not tried |
| [Job extras](#job-extras) | 0.11.0 | nothing extra | No |
| [Filters for jobs](#filters-for-jobs) | 0.11.0 | nothing extra | No |
| [Car Sounds link](#car-sounds-link) | 0.12.0 | KS Car Sounds | No |
| [Build names in the game](#build-names-in-the-game) | 0.13.0 | KS Workshop | No |
| [Time trials](#time-trials) | 0.13.0 | nothing extra | No |
| [Rivals](#rivals) | 0.14.0 | Time Trials | No |
| [Your own company](#your-own-company) | 0.15.0 | nothing extra | No |

## Rules for all of it

- Courier jobs always stay open, so no rule can end a career.
- Nothing is charged without a notification or a button press.
- Old saves open without changes. The original EifelRP can still open a save made here.
- EifelRP only reads the game's memory. The in-game extras talk to the game through small files and the game's own log.

---

## Phone and map

### Units and currency sign

Speeds, distances, gas and weights in miles, gallons and pounds, or in metric. Amounts with a dollar or a euro sign.

- **How:** Settings, **Units** and **Currency Sign**. Imperial and dollar are the defaults; the original only has metric and euro.
- **Numbers:** the sign changes, the amounts don't. €100 becomes $100.
- The GPS voice has its own clips for feet and miles.
- **Switch:** Units, Currency Sign.
- **Needs:** nothing extra.
- **State:** no record of a test in the game.

### Ctrl + drag

Moves the phone from anywhere on it, not only from the top bar.

- **How:** hold Ctrl and drag. It also works in Driving Mode.
- **Switch:** none.
- **Needs:** the phone window, not the browser.
- **State:** no record of a test in the game.

### Route on the in-game map

The phone's route also shows on the map of the in-game mod KS EvoNav.

- **How:** set a route or take a job. All screens share one route, held by the server: the phone, a paired real phone and the in-game map.
- **Switch:** none. Without KS EvoNav nothing is written.
- **Needs:** KS EvoNav in the game. It is not part of this repository.
- **State:** no record of a test in the game. KS EvoNav finds its own way to the goal, so its line can differ from the phone's.

### Real phone

Use EifelRP on your own phone or tablet over your home Wi-Fi: take jobs, set routes, use the bank and the garage.

- **How:** Settings, **Real Phone** ON, **Pair a Phone**, then scan the QR code. Step by step: [real_phone.md](../research/real_phone.md).
- **Numbers:** a code has 6 digits, works once, for 5 minutes, and is void after 5 wrong tries. Up to 10 phones. The port is always 18777.
- **Switch:** Real Phone. **OFF** at first.
- **Safety:** only paired phones get in. The connection is plain HTTP, so use it at home only, not on public or shared Wi-Fi. A paired phone can do everything in your career, including a reset.
- **Not on a real phone:** the radio, and settings for the PC's window and keys.
- **Needs:** phone and PC on the same home network.
- **State:** a real Android phone paired and connected. Not confirmed: a job or route from the phone showing up in the game, and anything on an iPhone.

### Tips

A short sentence for every button, switch and number.

- **How:** point at something with the mouse. On a touch screen press **?** first, then tap.
- **Switch:** Tips. ON at first.
- **Needs:** nothing extra.
- **State:** looked at in a browser. Not checked in the phone window in the game or on a real phone.

---

## Career

### License points

Speeding tickets now have a consequence.

- **How:** the license card on your driver profile shows your points and the course.
- **Numbers:**
  - 8 points suspend rides and NurbTaxi. Courier jobs stay open.
  - 15 miles (24 km) without a ticket clear one point.
  - A suspension ends after 25 miles (40 km) without a ticket. You then have 4 points. A new ticket starts the 25 miles over.
  - A course for €350 clears 2 points, once per 50 miles (80 km). While suspended, a course for €1,200 ends the suspension at once.
- **Switch:** License Points.
- **Needs:** nothing extra.
- **State:** outside the game only.

### Wear and servicing

Oil, tires and brakes wear for each car you own.

- **How:** Garage, **Shop**. Service the car parked at a garage, or call a mobile mechanic anywhere for 40% more.
- **Numbers:**

  | Part | Lasts in calm driving | Price, starter car |
  |---|---|---|
  | Oil and filter | 320 km (200 miles) | €90 |
  | Tires | 260 km (160 miles) | €260 |
  | Brakes | 400 km (250 miles) | €180 |

  High revs, hard cornering and hard braking wear them faster. A part is due at 25% left. Below 10% the service costs 60% more. Prices are multiplied by 1.5 for street, 2.2 for sport, 4 for super and 7 for GT cars.
- **Switch:** Wear & Servicing.
- **Needs:** nothing extra.
- **State:** outside the game only. Wear costs money but doesn't change how the car drives.

### Used car market

Cheaper cars, some with a hidden fault.

- **How:** Garage, **Used**. Pay for an inspection to see a fault, then make an offer. The seller's text can hold a hint.
- **Numbers:** 4 cars at a time, new ones after 45 minutes of driving. 4 in 10 have one of six faults. An inspection costs €60 for a starter car, more for higher classes. A fault you didn't find shows itself after 8 to 25 km.
- **Switch:** Used Car Market.
- **Needs:** nothing extra. You have to claim your free starter car first.
- **State:** outside the game only.

### Insurance and garage rent

One bill per 25 miles (40 km) you drive, never by real time.

- **How:** Bank, **Bills**.
- **Numbers:**
  - Insurance for a normal driver, per bill: a base of €60 (starter), €90 (street), €130 (sport), €200 (super) or €300 (GT), plus a small share of the car's value.
  - Your rate starts at 100% and stays between 60 and 200%. Tickets and crashes raise it, a period without them lowers it.
  - Insurance pays 70% of a repair, after the first €100.
  - Two cars are kept for free. The third costs €40 per bill, the fourth €60 more, the fifth €80 more. At most €1,000.
  - Automatic charges always leave you €500. What can't be paid stays open, and insurance pauses until then.
- **Switch:** Insurance & Garage Rent.
- **Needs:** nothing extra.
- **State:** outside the game only. A repair never costs more than €1,200, so insurance on an expensive car is mostly a cost.

### Car loans

Buy a dealer car with a down payment and pay the rest in parts.

- **How:** Garage, **Dealer**, choose a car. Bank, **Bills** shows the loan and pays it off early.
- **Numbers:** €2,000 to €60,000, and never more than your jobs have earned so far. At least 30% down. 8, 16 or 24 payments with 5, 9 or 13% interest on the whole amount, one payment per 25 miles. After 3 missed payments the bank takes the car back, but never your last car and never during a job. No new loan for 100 miles after that.
- **Switch:** Car Loans. Switching it off stops new loans; an open one goes on.
- **Needs:** nothing extra. Used and imported cars can't be financed.
- **State:** outside the game only.

### Your own company

Hire drivers who earn with your spare cars while you drive.

- **How:** the **Company** app. Found the company, pick a driver and one of your cars that you aren't driving. Call them back when you like.
- **Numbers:**
  - To found it: €45,000 earned with jobs, 20 jobs done, and €10,000.
  - A working day is 25 miles that **you** drive. With EifelRP closed or the game paused nobody earns.
  - A day brings in €400 times the driver's skill times the class's pay boost. The wage comes off that.

    | Driver | Skill | Wage per day |
    |---|---|---|
    | Nina | 85% | €110 |
    | Emre | 100% | €160 |
    | Gisela | 110% | €190 |
    | Kai | 125% | €240 |

  - Up to 3 drivers out at once. Each drives half your distance, and that wears the car. When a part is due, they bring the car back.
- If you need the car, just drive it. The trip ends and is paid up to there.
- **Switch:** Your Company. Off, everyone is paid and comes home, and the company stays yours.
- **Needs:** nothing extra.
- **State:** outside the game only. All prices and wages are guesses.

---

## Jobs

### Cargo space

Every car has its own room: passenger seat, back seat, behind the seats, trunk or front trunk.

- **How:** the courier board shows four jobs that fit your car, and up to two that don't, with the reason and which of your cars can do them. On an active job, tap a place on the car drawing to put the load there. Stand still for that.
- **Numbers:** 41 kinds of load in up to three sizes, 115 in all. A passenger counts as 68 kg plus 7 kg of bags. Small things go beside the driver first, big ones in the trunk. A `~` means an estimate.
- **Switch:** Cargo Space.
- **Needs:** nothing extra.
- **State:** looked at in demo mode only. The seats are measured in the game's car models. Most trunks have nothing under the lid in the game, so they use published figures or an estimate. Where a load lies changes what you see, not how the car drives.

### Loads use more gas

- **How:** the extra gas is its own line on the next pump bill.
- **Numbers:** 0.3 L per 100 kg and 100 km. That is a few cents per trip.
- **Switch:** Loads Use More Gas.
- **Needs:** nothing extra.
- **State:** outside the game only.

### Job extras

Courier pay that fits the job. The card shows why a job pays more.

- **Numbers:**
  - Big or heavy loads: up to 50% more. Delicate or valuable ones: 10 to 20%. Bendy roads: 5 to 15%.
  - About one job in four has a requirement. Missing it only costs that extra.

    | Requirement | Pays | Rule |
    |---|---|---|
    | Fragile | 35 to 50% | stay under 0.85 g; it counts after half a second |
    | Not a Scratch | 25 to 40% | no new damage on the way |
    | Discreet | 20 to 35% | no speeding ticket; there is a camera on the route |
    | Serve Hot | 30 to 50% | arrive in time |
    | Tidy Car | 20 to 30% | at most 10 points of damage on your car at the pickup |
    | Trunk Only | 20 to 30% | the load rides in the trunk |

  - All extras together stop at 150% of the base pay.
- **Switch:** Job Extras. The part for big loads needs Cargo Space.
- **Needs:** nothing extra.
- **State:** looked at in demo mode only. Not known: whether the limit for Fragile feels fair. Hills don't count, because the road map has no heights.

### Filters for jobs

- **How:** the filter button on Courier, Rides and NurbTaxi. Choose distance, cargo, size, guest, pay and more, and how to sort.
- What matches comes first and nothing disappears. New jobs are looked for with the filter in mind. The least pay only sorts: it never makes better jobs.
- **Switch:** none. Clear the filter to switch it off.
- **Needs:** nothing extra.
- **State:** looked at in demo mode only. NurbTaxi can't be sorted by distance, every guest drives the same lap.

### Car delivery

Take a customer's car to its owner.

- **How:** on the Courier board. Change to the named model in the game's garage and stop at the pickup. "Don't have it" hides a model you don't have.
- **Numbers:** two offers on top of the normal ones. Pay follows the customer's car, not yours. Damage costs €5 per point times the car's pay boost; under 5 points is free. The pay never goes below zero.
- **Switch:** Car Delivery.
- **Needs:** nothing extra, but you need that model in the game.
- **State:** outside the game only. EifelRP knows a car by its model, so any car of that model continues the delivery.

### Night work

- **Numbers:** from 22:00 to 06:00 on the game's clock, courier jobs, car deliveries and rides pay 25% more. NurbTaxi doesn't. At night two unmarked packages are offered too. They pay half as much again, and nothing if you are late.
- **Switch:** Night Work.
- **Needs:** nothing extra.
- **State:** outside the game only. If you set the game's time to night, the night rate counts too.

### Time trials

12 fixed routes of 2.4 to 7.3 miles (3.9 to 11.7 km) against the clock.

- **How:** the **Trials** app. Set a route to the start, stop there and drive off.
- **Numbers:**
  - The clock starts 120 m into the route and stops 120 m before its end. There is a checkpoint every 100 m, so a shortcut never counts.
  - Medal times come from a simulated car per class: gold is 15% slower than it, silver 28%, bronze 45%.
  - Gold pays 30% of what a courier job over the route pays, silver 20%, bronze 10%. Once per route and class; a better medal pays the difference.
  - A run ends when you are more than 120 m off the route, teleport, reset or repair the car, change cars or take a job. A pause stops the clock, except online.
- **Switch:** Time Trials.
- **Needs:** nothing extra.
- **State:** not driven in the game yet. Not known: whether the medal times are fair, and whether the roads from Breidscheid and Adenau to Meuspath are in the game as on the map. Speed cameras still fine you.

### Rivals

Tobi, Jonas, Sofie and Renate text you when they beat your time.

- **How:** finish a time trial. An answer comes half an hour later at the earliest, in **Messages**. Beat it on the same route with a car of the same class.
- **Numbers:** they are 0.3 to 2.5% faster than you. At most one new text every four hours and three open at once. The first win per route and class pays 3% of a courier job over the route. They never get closer than 5% to the simulated car, so they can be beaten.
- **Switch:** Rivals.
- **Needs:** Time Trials switched on.
- **State:** not tried in the game yet. The margins are guesses.

---

## Cars

### Builds and fitting them

Save the parts, wheels and paint of a car under a name, see what differs from the car now, and fit it again.

- **How:** Garage, **Shop**. Save the build there. In the game's paint shop press **EifelRP builds**, choose it, then press the game's own Apply.
- **Numbers:** up to 40 builds.
- **Switch:** none.
- **Needs:** nothing extra to save builds. KS Workshop to fit them.
- **State:** **works in the game** on the MX-5: a build went on in one press and stayed after Apply. Other cars were not tried. Fitting a build doesn't repaint the car yet. It only works in the paint shop, not in the free roam garage.

### Parts shop

Parts you fit in the game cost money in your career.

- **How:** park at a garage on the map and open Garage, **Shop**. A part you fitted without buying shows up as a bill.
- **Numbers:** each garage has a specialty that is 15% cheaper there. A part is paid once per car model. Parts already on a car when EifelRP first sees it are free.
- **Switch:** Pay for New Parts.
- **Needs:** KS Workshop for the full list of parts. Open the paint shop once with the car.
- **State:** the list of parts came through in the game. Buying one was not tried.

### Build names in the game

The game's own car lists show the build's name behind each car, so you can tell copies apart.

- **How:** it happens by itself. It shows the build on the car now, or else the name you gave the car.
- **Switch:** Build Names in the Game.
- **Needs:** KS Workshop 0.3.0.
- **State:** not tried in the game yet. When EifelRP isn't sure which copy is which, it shows no name. Driving that copy once and leaving the session settles it.

### Car pictures and 3D car

A picture of every car, and a 3D car in the Shop that shows parts before you pay.

- **Numbers:** the pictures take up to about 85 seconds at the first start, and about 20 MB. A 3D car takes about 5 MB; the last 12 are kept.
- **Switch:** Car Pictures, and 3D Car in the Shop.
- **Needs:** the game on this PC. The pictures and models are made from your own game and stay in `data/car_pictures/`. Don't share them.
- **State:** looked at in a browser, not in the phone window in the game. Race liveries are missing on the 3D car. The Huracan GT3 EVO2 shows the Super Trofeo.

---

## In the game, single player only

### Real weight

Cargo and passengers make the car heavier in the game's physics.

- **How:** it happens by itself at pickup and drop-off. The phone shows what was asked for, and what the car weighs when you stand still.
- **Numbers:** up to 100 kg, which is the game's own limit. A heavier load counts as 100. The weight goes off again when the job ends, and about 20 seconds after EifelRP closes.
- **How it works:** KS Weight sends the game's own ballast command to the single player server on your PC. EifelRP and the app both check that it is single player, and send nothing on other people's servers.
- **Switch:** Real Weight.
- **Needs:** KS Weight, single player free roam.
- **State:** with a test app, asking for 80 kg made the car about 75 kg heavier, and it came off again. The real app sent 1 kg from the driving page. Not tried: a heavy load with the real app. The weight is spread over the whole car, so trunk or seat makes no difference.

### Cargo you can see

The load of your job stands in the car, where the phone says it is.

- **How:** take the car **Mazda MX-5 NA (EifelRP Cargo)**. Stop at the pickup and press **LOAD CARGO (EIFELRP)**; at the drop-off press **UNLOAD CARGO (EIFELRP)**. Move the load on the phone and it moves in the car. If you see the wrong load, press "I see something else" on the phone.
- **Numbers:** 115 simple objects of our own, in every place they fit: 234 positions. By our sums loading takes about 2 seconds, 4 at most.
- **How it works:** one fitted part holds every object. EifelRP presses the game's Optional Animation keys to pick one while it is hidden, and KS Cargo shows it with a switch the MX-5 doesn't use. EifelRP presses only those keys, only in single player, standing still, with the game in front.
- It is a car of its own, so the game's MX-5 stays as it is. EifelRP counts it as the MX-5 NA you own.
- **Switch:** Visible Cargo, and Cargo Key for the key presses. With Cargo Key off you press the keys yourself; the phone says which.
- **Needs:** KS Cargo, the cargo package, single player free roam, an MX-5 NA. **Make the package on your own PC and never share it.**
- **State:**
  - Worked in the game: a test box that appears and keeps the car's damage and fuel, picking one of five objects with the key, and the separate cargo car.
  - Not tried: the real package with all loads, LOAD CARGO and UNLOAD CARGO.
  - No other car has objects.
- **Online:** the phone warns you when the package is installed and you go online. Take it out first, see [INSTALL.md](INSTALL.md).

### Car Sounds link

Tells the mod KS Car Sounds what is on board, who the passenger is, and how worn and damaged the car is.

- **How:** it happens by itself. EifelRP writes one small file, `on_board.json`, in the mod's folder.
- **Switch:** Car Sounds. It only shows when the mod is installed.
- **Needs:** [KS Car Sounds](../../KS_Car_Sounds/README.md).
- **State:** not tried in the game yet. KS Car Sounds 1.8.0 has sounds for all of it: cargo, the passenger, and more noise the more worn and damaged the car is.

---

## Smaller changes

- Demo mode never writes to files the game reads.
- A console that can't show an arrow no longer stops EifelRP.
- At the start EifelRP makes one copy of an existing career in `_backups`. It also starts the KS helpers for turn signal sounds and the parking brake, if they are in `Saved Games\ACE`.

## Not possible, or not there yet

- Changing parts in the free roam garage: the game doesn't answer there (tested in 0.10.1).
- Cargo that slides and tips, accessories, pickups and vans, places beyond the invisible walls: ideas in [ROADMAP.md](../ROADMAP.md).
