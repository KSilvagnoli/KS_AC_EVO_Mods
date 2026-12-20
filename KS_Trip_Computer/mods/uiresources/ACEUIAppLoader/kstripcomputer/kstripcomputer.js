/*
 * KS Trip Computer -- the numbers a car's trip computer shows: fuel economy, the miles left in the
 * tank, and the distance, time and speed of this trip. As a small window, as gauges, or both.
 * This file does the sums, the window and the settings; gauges.js draws the gauges.
 *
 * It only reads what the game's UI already knows about your car (speed and fuel) and adds it up, ten
 * times a second. It never changes anything in the game.
 */
(function () {
    const me = ACEUIAppLoader.app("kstripcomputer");

    const NAME = "kstripcomputer";
    const GAUGES = ACEUIAppLoader.shared.get("kstripcomputer.gauges");
    const percar = ACEUIAppLoader.shared.get("kstripcomputer.percar");
    const garage = ACEUIAppLoader.shared.get("kstripcomputer.mileage");
    const SAMPLE_MS = 100;
    const DRAW_MS = 500;
    const SAVE_MS = 3000;
    /** A longer gap than this isn't driving: a menu, a loading screen. */
    const LONGEST_STEP_S = 0.5;
    /** Nothing at all changes for this many samples while "moving": the game is paused. */
    const FROZEN_SAMPLES = 3;
    const MOVING_MS = 0.5;
    /** More fuel than this gone in one sample is not the engine: another car, or the tank was set. */
    const MOST_FUEL_STEP = 0.1;
    /** Economy right now: over this many samples. */
    const NOW_SAMPLES = 30;
    /** The miles left follow how you drove over roughly the last few miles. */
    const BLOCK_KM = 0.1;
    const RECENT_KM = 5;
    const FIRST_GUESS_KM = 0.3;
    const CARS_KEPT = 40;
    /** The bars of the gauges: one for every half mile, the newest twelve. */
    const BAR_KM = 0.8;
    const BARS_KEPT = 12;
    const AWAY_MS = 600000;         // not driven for longer than this: the gauges greet you again

    const SAME_CAR_SAMPLES = 10;
    const TANK_TOLERANCE = 0.02;

    const KM_TO_MI = 0.621371;
    const L_TO_GAL = 0.264172;
    const MPG_TOP = 99.9;
    const KM_PER_L_PER_MPG = 0.425144;
    const FULL_KM_PER_PERCENT = 8;  // the end of the dial for a battery: 800 km on a full one
    const LOW_KM = 48;      // 30 miles
    const EMPTY_KM = 16;    // 10 miles
    const NOTHING = "--";

    /** Each line: its name in the settings, its label, whether it shows to begin with, and what it means. */
    const LINES = [
        ["now", "Right now", true, "Fuel economy at this moment. Floor it and it drops to 5 mpg. Coast and it climbs to 99."],
        ["average", "Average", true, "Fuel economy of the whole trip so far."],
        ["range", "Range", true, "How far the fuel left takes you, going by your last few miles. Amber under 30 miles, red under 10."],
        ["distance", "Distance", true, "How far you drove since the trip started."],
        ["time", "Time", true, "Time on the move, in hours and minutes. Waiting at a light doesn't count."],
        ["speed", "Average speed", false, "The distance divided by the time on the move."],
        ["left", "Fuel left", false, "What is in the tank right now. For an electric car, the charge of the battery."],
        ["used", "Fuel used", false, "What this trip burned so far."],
        ["mileage", "Mileage", true, "The car's own odometer, the one your garage shows. A car you don't own has none."]
    ];
    const SHOW_KEY = "show_";

    const get = function (key) { return ACEUIAppLoader.settings.get(NAME, key); };

    // ---- the trip ----------------------------------------------------------------

    const newTrip = function () { return { km: 0, s: 0, fuel: 0 }; };

    const trip = {
        total: newTrip(),
        cars: {},           // what each car uses per km, so the range is right from the start
        car: "",            // which of those it is
        last: null,         // the sample before
        frozen: 0,
        other: 0,           // samples in a row that say it is another car
        recent: [],         // the last seconds, for the economy right now
        block: { km: 0, fuel: 0 },
        bar: { km: 0, fuel: 0 },
        bars: [],           // km per liter (or per percent) of the last half miles
        ignition: null,
        miles: { id: "", base: 0, km: 0 },
        rate: null,         // km per liter right now, smoothed, from the game  // the car's odometer: what the garage said, and what was driven since
        dirty: false,
        restored: false     // nothing is saved before the old trip is back
    };

    const restart = function (why) {
        trip.total = newTrip();
        trip.bar = { km: 0, fuel: 0 };
        trip.bars = [];
        trip.dirty = true;
        me.log("new trip: " + why);
    };

    const isElectric = function (car) {
        const low = car.low_frequency;
        const kind = low ? low.engine_type : null;

        return kind === 1 || /elec/i.test(String(kind));
    };

    /** What the game says right now. For an electric car "fuel" is the percentage of the battery. */
    const read = function (car) {
        const electric = isElectric(car);
        const share = car.fuel_liter_current_quantity_percent || (electric ? car.kers_charge_perc : 0) || 0;
        const liters = car.fuel_liter_current_quantity || 0;
        return {
            speed: Math.abs(car.display_speed_ms || 0),
            fuel: electric ? share * 100 : liters,
            electric: electric,
            running: Boolean(car.is_engine_running) || electric,
            share: share,
            // the game's UI doesn't name the car here; its steering, gears and tank tell cars apart
            kind: (electric ? "electric" : "fuel") + "/" + Math.round(car.car_steer_lock || 0)
                + "/" + ((car.low_frequency && car.low_frequency.max_gears) || 0),
            tank: electric ? 100 : (share > 0 ? liters / share : 0),
            stamp: [car.display_speed_ms, car.rpm, car.fuel_liter_current_quantity, car.current_km].join("|"),
            id: String(car.player_car_id || ""),
            // the game's own economy of this moment, in km per liter: 0 while nothing is burned, as when you coast
            game: typeof car.instantaneous_km_per_fuel_liter === "number" ? car.instantaneous_km_per_fuel_liter
                : (typeof car.km_per_fuel_liter === "number" ? car.km_per_fuel_liter : null),
            odometer: typeof car.total_km === "number" ? car.total_km : 0
        };
    };

    /** Does that sample come from the car with this name ("fuel/900/5/45.0": kind, steering, gears, tank)? */
    const isCar = function (next, name) {
        const at = name.lastIndexOf("/");
        const tank = Number(name.slice(at + 1));

        if (name.slice(0, at) !== next.kind) { return false; }

        // the less there is in the tank, the less exactly its size shows
        return Math.abs(next.tank - tank) <= tank * (TANK_TOLERANCE + 0.01 / Math.max(next.share, 0.01));
    };

    const nameOf = function (next) {
        const known = Object.keys(trip.cars).filter(function (name) { return isCar(next, name); });

        return known[0] || next.kind + "/" + next.tank.toFixed(1);
    };

    const perKm = function () {
        const known = trip.cars[trip.car];

        return known ? known.per_km : 0;
    };

    const keepCar = function (perKmNow) {
        const names = Object.keys(trip.cars);

        trip.cars[trip.car] = { per_km: perKmNow, at: Date.now() };

        if (names.length > CARS_KEPT) {
            names.sort(function (a, b) { return trip.cars[a].at - trip.cars[b].at; });
            delete trip.cars[names[0]];
        }
    };

    /** Every 100 m, let the way you drive now count for a bit more. */
    const learn = function (km, fuel) {
        const block = trip.block;

        block.km += km;
        block.fuel += fuel;

        const known = perKm();

        if (block.km < (known ? BLOCK_KM : FIRST_GUESS_KM) || block.fuel <= 0) { return; }

        const weight = known ? 1 - Math.exp(-block.km / RECENT_KM) : 1;

        keepCar(known + (block.fuel / block.km - known) * weight);
        trip.block = { km: 0, fuel: 0 };
    };

    /** Every half mile is one bar of the gauges. */
    const note = function (km, fuel) {
        const bar = trip.bar;

        bar.km += km;
        bar.fuel += fuel;

        if (bar.km < BAR_KM) { return; }

        trip.bars.push(bar.fuel > 0 ? Number((bar.km / bar.fuel).toFixed(2)) : 1000);

        if (trip.bars.length > BARS_KEPT) { trip.bars.shift(); }

        trip.bar = { km: 0, fuel: 0 };
    };

    const enter = function (id) {
        const before = trip.car;

        trip.car = id;
        trip.recent = [];
        trip.block = { km: 0, fuel: 0 };
        trip.dirty = true;

        if (before && get("start") === "car") { restart("another car"); }
    };

    const sample = function (car, now) {
        const next = read(car);
        const last = trip.last;

        trip.last = next;
        next.at = now;
        rateNow(next);

        if (next.id && trip.miles.id !== next.id) {
            trip.miles = { id: next.id, base: next.odometer, km: 0, from: next.odometer > 0 ? "the HUD" : "" };
            findMileage(trip.miles);
        } else if (!trip.miles.base && next.odometer > 0) {
            trip.miles.base = next.odometer;
            trip.miles.from = "the HUD";
        }

        if (!(next.tank > 0)) { return; }       // still loading, or no fuel gauge at all

        if (!trip.car || !isCar(next, trip.car)) {
            trip.other += 1;

            if (!trip.car || trip.other >= SAME_CAR_SAMPLES) { enter(nameOf(next)); }

            return;
        }

        trip.other = 0;

        if (!last || last.kind !== next.kind) { return; }

        const seconds = (now - last.at) / 1000;

        trip.frozen = next.stamp === last.stamp ? trip.frozen + 1 : 0;

        if (seconds <= 0 || seconds > LONGEST_STEP_S || trip.frozen >= FROZEN_SAMPLES) { return; }

        const moving = next.speed > MOVING_MS;
        const km = moving ? (next.speed + last.speed) / 2 * seconds / 1000 : 0;
        let fuel = last.fuel - next.fuel;

        // a battery also charges under braking; a tank only fills at the pump, and that isn't the trip's doing
        if (Math.abs(fuel) > MOST_FUEL_STEP || (fuel < 0 && !next.electric)) { fuel = 0; }

        trip.total.km += km;
        trip.miles.km += km;
        trip.total.s += moving ? seconds : 0;
        trip.total.fuel += fuel;
        trip.recent.push([km, fuel]);

        if (trip.recent.length > NOW_SAMPLES) { trip.recent.shift(); }

        if (km || fuel) {
            learn(km, fuel);
            note(km, fuel);
            trip.dirty = true;
        }
    };

    /** The ids this car may go by: the HUD's, and the one free roam lists it under. */
    const carIds = function (miles) {
        const roam = window.ModelUIFreeRoamState;
        const cars = roam && roam.cars_on_freeroam;
        const mine = cars && typeof cars.filter === "function" ? cars.filter(function (one) { return one && one.is_player; })[0] : null;

        return [miles.id].concat(mine && mine.car_guid ? [mine.car_guid] : []);
    };

    /**
     * On the road the game gives the HUD 0 for the mileage. The garage shows it, and mileage.js notes it there; failing
     * that, the game is asked for the current car, as car selection does.
     */
    const findMileage = function (miles) {
        if (miles.base > 0) { return; }

        const noted = garage ? garage.lookup(carIds(miles)) : null;

        if (noted) {
            miles.base = noted.km;
            miles.from = "the garage";
            me.log("mileage " + noted.km.toFixed(1) + " km, from the garage" + (noted.name ? " (" + noted.name + ")" : ""));

            return;
        }

        const vehicles = window.VEHICLES;

        if (!vehicles || !vehicles.Client || typeof vehicles.Client.request !== "function") {
            me.log("no mileage for this car yet: open it in the garage once (" + carIds(miles).join(", ") + ", "
                + (garage ? garage.count() : 0) + " cars noted)");

            return;
        }

        try {
            vehicles.Client.request("CurrentCar", { mode: vehicles.dataFilters ? vehicles.dataFilters.carSelectionMode : undefined }, function (data) {
                const model = data && data.model;
                const km = model ? Number(model.total_km) : 0;

                me.log("the game's current car: " + (model ? (model.display_name || model.name) + ", " + km + " km, id " + model.car_guid : "no answer"));

                if (trip.miles === miles && isFinite(km) && km > 0 && !(miles.base > 0)) {
                    miles.base = km;
                    miles.from = "the game";
                }
            });
        } catch (e) {
            me.log("could not ask the game for the mileage: " + ACEUIAppLoader.errorText(e));
        }
    };

    /**
     * The car's mileage in km, or null for a car you don't own. The game keeps it in whole km and may only add to
     * it at the end of a drive, so what was driven since is added, and the bigger of the two wins.
     */
    const mileage = function () {
        const last = trip.last;
        const miles = trip.miles;

        if (!last || !miles.id || miles.id !== last.id || !(miles.base > 0 || last.odometer > 0)) { return null; }

        return Math.max(last.odometer, miles.base + miles.km);
    };

    // ---- from numbers to text ----------------------------------------------------

    const us = function () { return get("units") !== "metric"; };

    /** Miles per gallon or liters per 100 km; for a battery, the distance one tenth of the charge gives. */
    const economy = function (km, fuel, electric) {
        if (electric) {
            return fuel > 0 ? [(km / fuel * 10 * (us() ? KM_TO_MI : 1)).toFixed(1), us() ? "mi/10%" : "km/10%"]
                : [NOTHING, us() ? "mi/10%" : "km/10%"];
        }

        if (us()) {
            return [Math.min(MPG_TOP, fuel > 0 ? km * KM_TO_MI / (fuel * L_TO_GAL) : MPG_TOP).toFixed(1), "mpg"];
        }

        return [km > 0 ? Math.min(MPG_TOP, fuel / km * 100).toFixed(1) : NOTHING, "L/100km"];
    };

    const distance = function (km) {
        const value = us() ? km * KM_TO_MI : km;

        return [value.toFixed(value < 100 ? 1 : 0), us() ? "mi" : "km"];
    };

    const amount = function (fuel, electric) {
        if (electric) { return [String(Math.round(fuel)), "%"]; }

        const value = us() ? fuel * L_TO_GAL : fuel;

        return [value.toFixed(value < 10 && us() ? 2 : 1), us() ? "gal" : "L"];
    };

    const clock = function (seconds) {
        const minutes = Math.floor(seconds / 60);
        const rest = minutes % 60;

        return [Math.floor(minutes / 60) + ":" + (rest < 10 ? "0" : "") + rest, "h"];
    };

    const GAME_TOP_KM_PER_L = 42.5;     // 99.9 mpg
    const RATE_EASE = 0.12;             // a second or so to settle, like a real trip computer

    /**
     * Fuel economy right now, from the game's own figure, smoothed. The tank alone can't say it: its level moves in
     * small steps, so over a few seconds it mostly hasn't moved at all, which read as 99.9 mpg.
     */
    const rateNow = function (next) {
        if (next.electric || next.game === null) { trip.rate = null; return; }

        if (next.speed <= MOVING_MS) { trip.rate = 0; return; }

        if (next.at - (trip.rateLogged || 0) > 60000) {
            trip.rateLogged = next.at;
            me.log("right now: the game says " + next.game.toFixed(2) + " km/L, smoothed " + (trip.rate || 0).toFixed(2)
                + ", the tank over the last seconds " + (sum(1) > 0 ? (sum(0) / sum(1)).toFixed(2) : "-") + " km/L");
        }

        const value = next.game > 0 ? Math.min(GAME_TOP_KM_PER_L, next.game) : GAME_TOP_KM_PER_L;

        trip.rate = trip.rate ? trip.rate + (value - trip.rate) * RATE_EASE : value;
    };

    const sum = function (index) {
        return trip.recent.reduce(function (total, one) { return total + one[index]; }, 0);
    };

    /** The value and unit of every line, and how far the fuel reaches (km, or null). */
    const readings = function () {
        const last = trip.last || { fuel: 0, tank: 0, electric: false, running: false };
        const total = trip.total;
        const electric = last.electric;
        const nowKm = sum(0);
        const each = perKm();
        const reach = each > 0 && last.tank > 0 ? Math.max(0, last.fuel / each) : null;
        const blank = function (pair) { return [NOTHING, pair[1]]; };
        const started = total.km > 0.05;
        const rate = trip.rate;
        const rightNow = rate > 0 ? economy(rate, 1, false) : economy(nowKm, sum(1), electric);

        if (nowKm <= 0 && us() && !electric) { rightNow[0] = last.running ? "0.0" : NOTHING; }

        return {
            reach: reach,
            now: rightNow,
            average: started ? economy(total.km, total.fuel, electric) : blank(economy(1, 1, electric)),
            range: reach === null ? blank(distance(0)) : [String(Math.round(reach * (us() ? KM_TO_MI : 1))), us() ? "mi" : "km"],
            distance: distance(total.km),
            time: clock(total.s),
            speed: [started ? String(Math.round(total.km / total.s * 3600 * (us() ? KM_TO_MI : 1))) : NOTHING, us() ? "mph" : "km/h"],
            left: last.tank > 0 ? amount(last.fuel, electric) : blank(amount(0, electric)),
            used: amount(Math.max(0, total.fuel), electric),
            mileage: mileageText()
        };
    };

    /** 12,345.6 mi */
    const mileageText = function () {
        const km = mileage();
        const unit = us() ? "mi" : "km";

        if (km === null) { return [NOTHING, unit]; }

        const parts = (us() ? km * KM_TO_MI : km).toFixed(1).split(".");

        return [parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ",") + "." + parts[1], unit];
    };

    /** The same for the gauges: how far each one is, from 0 to 1. */
    const gaugeReadings = function () {
        const said = readings();
        const last = trip.last || { fuel: 0, share: 0, electric: false, running: false };
        const total = trip.total;
        const full = last.electric ? FULL_KM_PER_PERCENT : get("full") * KM_PER_L_PER_MPG;
        const part = function (km, fuel) { return km <= 0 ? 0 : (fuel > 0 ? Math.min(1, km / fuel / full) : 1); };
        const now = trip.rate > 0 ? part(trip.rate, 1) : part(sum(0), sum(1));
        const average = total.km > 0.05 ? part(total.km, total.fuel) : null;

        return {
            now: now,
            average: average,
            share: last.share || 0,
            distance: (get("odometer") === "car" && mileage() !== null ? mileage() : total.km) * (us() ? KM_TO_MI : 1),
            history: trip.bars.map(function (one) { return Math.min(1, one / full); }),
            eco: last.running && now > 0 && now >= (average === null ? 0.5 : average * 1.1),
            reach: said.reach === null ? "" : (said.reach < EMPTY_KM ? "empty" : (said.reach < LOW_KM ? "low" : "")),
            electric: last.electric,
            text: said
        };
    };

    // ---- settings ----------------------------------------------------------------

    const onPage = function (page) { return function () { return get("page") === page; }; };
    const wanted = { sweep: null, forget: null };     // set by attach: the buttons below need the gauges

    /**
     * What each car keeps for itself: where the window and the gauges are and every setting, but the units, the
     * keys, how a trip starts and the switch for this itself, which are about you rather than the car.
     */
    const SHARED_KEYS = ["page", "units", "start", "toggleKey", "resetKey", "per_car"];
    const perCarKeys = function () {
        return (ACEUIAppLoader.settings.specs(NAME) || []).filter(function (spec) {
            return ["toggle", "range", "choice"].indexOf(spec.type) >= 0 && SHARED_KEYS.indexOf(spec.key) < 0;
        }).map(function (spec) { return spec.key; });
    };

    const size = me.scaleSpec({ label: "Size", value: 1, min: 0.6, max: 2, step: 0.1 });

    size.hint = "How big the window is. 1.5 is half again as big, easy to read from farther away.";

    ACEUIAppLoader.settings.define(NAME, [
        {
            key: "display", type: "choice", label: "Show", value: "both", options: ["window", "gauges", "both"], segmented: true,
            labels: { window: "Window", gauges: "Gauges", both: "Both" },
            hint: "Window: the numbers in a list. Gauges: a glowing dial with fuel and an odometer. You can move each one by itself."
        },
        {
            key: "page", type: "choice", label: "Settings for", value: "trip", options: ["trip", "window", "gauges"], segmented: true,
            labels: { trip: "The trip", window: "Window", gauges: "Gauges" },
            hint: "The trip: units, numbers and keys. Window and Gauges: how each of them looks."
        },
        { key: "trip_main", type: "section", label: "Trip", when: onPage("trip") },
        {
            key: "units", type: "choice", label: "Units", value: "us", options: ["us", "metric"], segmented: true,
            labels: { us: "US", metric: "Metric" },
            hint: "US: miles, gallons and mpg. Metric: kilometers, liters and liters per 100 km."
        },
        {
            key: "start", type: "choice", label: "New trip", value: "car", options: ["car", "hand"], segmented: true,
            labels: { car: "With each car", hand: "Only by hand" },
            hint: "With each car: changing cars starts at zero. Only by hand: it runs on until you press Reset."
        },
        {
            key: "reset", type: "action", label: "Reset the trip", button: "Reset",
            hint: "Sets distance, time and fuel used back to zero. The range stays: it belongs to the car.",
            press: function () { restart("settings"); }
        },
        { key: "lines", type: "section", label: "Numbers", flow: "chips", when: onPage("trip") }
    ].concat(LINES.map(function (line) {
        return { key: SHOW_KEY + line[0], type: "toggle", label: line[1], value: line[2], hint: line[3] };
    }), [
        { key: "keys", type: "section", label: "Keys", when: onPage("trip") },
        {
            key: "toggleKey", type: "key", label: "Show or hide", value: "",
            hint: "A key that shows and hides the trip computer. Click, then press a free key, for example F8."
        },
        {
            key: "resetKey", type: "key", label: "Reset the trip", value: "",
            hint: "A key that starts a new trip. Click, then press a free key, for example F7."
        },
        { key: "each_car", type: "section", label: "Each car", when: onPage("trip") },
        {
            key: "per_car", type: "toggle", label: "Each car its own", value: true,
            hint: "Each car keeps where you put the window and the gauges, which numbers show and their look. A car you haven't changed yet takes the last car's."
        },
        {
            key: "forget", type: "action", label: "This car", button: "Use the shared layout",
            when: function () { return get("page") === "trip" && get("per_car") !== false; },
            hint: "Forgets this car's own layout. It keeps what you see now until you change something, like a new car.",
            press: function () { if (wanted.forget) { wanted.forget(); } }
        },
        { key: "look", type: "section", label: "Window", when: onPage("window") },
        {
            key: "shape", type: "choice", label: "Shape", value: "list", options: ["list", "strip"], segmented: true,
            labels: { list: "List", strip: "One line" },
            hint: "List: the numbers below each other. One line: side by side, for example under the mirror."
        },
        size,
        {
            key: "dark", type: "range", label: "Background", value: 75, min: 0, max: 100, step: 5, unit: "%", digits: 0,
            hint: "How dark the background is. 0 leaves only the text, 100 is solid black."
        },
        {
            key: "resetButton", type: "toggle", label: "Reset button", value: true,
            hint: "Shows a small Reset button in the window. Turn it off if you press it by accident."
        },
        { key: "gauge_look", type: "section", label: "Gauges", when: onPage("gauges") },
        {
            key: "gauge", type: "choice", label: "Shape", value: "dial", options: ["dial", "row"], segmented: true,
            labels: { dial: "Dial", row: "Icons" },
            hint: "Dial: a round gauge with the fuel and the odometer beside it. Icons: one slim line, the calmest of all."
        },
        {
            key: "gaugeSize", type: "range", label: "Size", value: 1, min: 0.5, max: 3, step: 0.1, digits: 1,
            hint: "How big the gauges are. 1.5 is half again as big."
        },
        {
            key: "full", type: "range", label: "Dial goes up to", value: 60, min: 20, max: 150, step: 10, unit: "mpg", digits: 0,
            hint: "A full dial. Try 30 for a thirsty sports car, so the dial moves more."
        },
        {
            key: "odometer", type: "choice", label: "Odometer", value: "car", options: ["car", "trip"], segmented: true,
            labels: { car: "The car's", trip: "This trip" },
            hint: "The car's: its own mileage, as in your garage. This trip: the distance since the trip started. A car you don't own shows the trip."
        },
        {
            key: "sweep", type: "toggle", label: "Sweep at the start", value: true,
            hint: "All gauges run up and back down once when you switch the ignition on, as in many real cars."
        },
        {
            key: "try", type: "action", label: "Try the sweep", button: "Sweep",
            hint: "Runs the gauges up and back down now.",
            press: function () { if (wanted.sweep) { wanted.sweep(); } }
        },
        { key: "gauge_light", type: "section", label: "Light", when: onPage("gauges") },
        {
            key: "colors", type: "choice", label: "Colors", value: "real", options: ["real", "amber", "white"], segmented: true,
            labels: { real: "Real", amber: "Amber", white: "White" },
            hint: "Real: green when you save fuel, red when you burn it. Amber or white: one color for everything."
        },
        {
            key: "bright", type: "range", label: "Brightness", value: 95, min: 20, max: 100, step: 5, unit: "%", digits: 0,
            hint: "How bright the gauges are. Try 60 at night."
        },
        {
            key: "glow", type: "range", label: "Glow", value: 40, min: 0, max: 100, step: 10, unit: "%", digits: 0,
            hint: "The soft shine around what's lit. 0 is flat and clean."
        },
        {
            key: "unlit", type: "range", label: "Unlit parts", value: 10, min: 0, max: 50, step: 5, unit: "%", digits: 0,
            hint: "How much you see of the parts that are off. 0 hides them."
        },
        {
            key: "gaugeDark", type: "range", label: "Background", value: 0, min: 0, max: 100, step: 5, unit: "%", digits: 0,
            hint: "A dark plate behind the gauges. Helps on a bright road. 0 is none."
        }
    ]), { width: "28rem", hints: "footer" });

    // ---- the window --------------------------------------------------------------

    const make = function (parent, kind, text) {
        const node = ACEUIAppLoader.dom.div({}, text);

        node.className = "kt-" + kind;
        parent.appendChild(node);

        return node;
    };

    const create = function (root) {
        root.innerHTML = "";
        root.classList.add("ks-trip");

        const back = make(root, "back");
        const header = make(root, "header");

        make(header, "title", "TRIP COMPUTER");

        const reset = make(header, "reset", "RESET");
        const rows = make(root, "rows");
        const lines = {};

        reset.setAttribute("data-nodrag", "");
        LINES.forEach(function (line) {
            const row = make(rows, "row");

            make(row, "label", line[1]);

            const reading = make(row, "reading");

            lines[line[0]] = { row: row, value: make(reading, "value", NOTHING), unit: make(reading, "unit"), shown: "" };
        });

        return { root: root, back: back, reset: reset, lines: lines, sampled: 0, drawn: 0, saved: 0 };
    };

    const dress = function (state) {
        const strip = get("shape") === "strip";

        ACEUIAppLoader.dom.setClass(state.root, "kt-strip", strip);
        ACEUIAppLoader.dom.setClass(state.root, "kt-away", get("display") === "gauges");
        state.back.style.opacity = String(get("dark") / 100);
        state.reset.style.display = get("resetButton") ? "block" : "none";
        LINES.forEach(function (line) {
            ACEUIAppLoader.dom.setClass(state.lines[line[0]].row, "kt-off", !get(SHOW_KEY + line[0]));
        });
        state.drawn = 0;
    };

    const dressGauges = function (state) {
        state.gauges.build();
        ACEUIAppLoader.dom.setClass(state.gauges.root, "kt-away", get("display") === "window");
    };

    const draw = function (state) {
        const said = readings();

        LINES.forEach(function (line) {
            const part = state.lines[line[0]];
            const pair = said[line[0]];
            const text = pair.join(" ");

            if (text === part.shown) { return; }

            part.shown = text;
            part.value.textContent = pair[0];
            part.unit.textContent = pair[1];
        });

        const range = state.lines.range.row;
        const reach = said.reach;

        ACEUIAppLoader.dom.setClass(range, "kt-low", reach !== null && reach < LOW_KM && reach >= EMPTY_KM);
        ACEUIAppLoader.dom.setClass(range, "kt-empty", reach !== null && reach < EMPTY_KM);
    };

    const save = function () {
        if (!trip.dirty || !trip.restored) { return; }

        trip.dirty = false;
        me.remember("trip", { total: trip.total, cars: trip.cars, car: trip.car, bars: trip.bars, at: Date.now() });
    };

    /** Pick the trip up where it was. What was driven since the page loaded is added to it. */
    const restore = function () {
        const was = me.recall("trip", null);
        const total = was && was.total;

        if (!total || typeof total.km !== "number" || typeof total.s !== "number" || typeof total.fuel !== "number") { return false; }

        trip.at = Number(was.at) || 0;
        Object.keys(was.cars || {}).forEach(function (id) {
            if (!trip.cars[id]) { trip.cars[id] = was.cars[id]; }
        });

        if (trip.car && was.car && !isCar(trip.last, was.car) && get("start") === "car") { return true; }

        trip.total = { km: trip.total.km + total.km, s: trip.total.s + total.s, fuel: trip.total.fuel + total.fuel };
        trip.car = trip.car || was.car || "";
        trip.bars = (Array.isArray(was.bars) ? was.bars : []).concat(trip.bars).slice(-BARS_KEPT);

        return true;
    };

    /** After a restart of the game its storage arrives a moment later than this page. */
    const restoreSoon = function () {
        trip.restored = restore();

        if (trip.restored) { return; }

        const done = function () {
            trip.restored = trip.restored || restore() || true;
        };

        ACEUIAppLoader.persist.whenHudReady(done, { onTimeout: done });
    };

    const tick = function (state) {
        const now = Date.now();

        if (now - state.sampled < SAMPLE_MS) { return; }

        state.sampled = now;

        const car = window.ModelCurrentCar;
        const mine = Boolean(car && car.has_focused_car && car.is_player_car !== false);

        ACEUIAppLoader.dom.setClass(state.root, "kt-no-car", !mine);
        ACEUIAppLoader.dom.setClass(state.gauges.root, "kt-no-car", !mine);

        if (mine) {
            const ignition = Boolean(car.is_ignition_on);
            const gettingIn = trip.ignition === null ? now - (trip.at || 0) > AWAY_MS : !trip.ignition;

            if (ignition && gettingIn && get("sweep")) { state.gauges.sweep(now); }

            trip.ignition = ignition;
            sample(car, now);

            if (state.percar) { state.percar.tick(car, now); }

            if (!state.told && trip.car) {
                state.told = true;
                me.log("car " + trip.car + ", fuel " + trip.last.fuel.toFixed(2) + (trip.last.electric ? " %" : " L")
                    + ", uses " + (perKm() * 100).toFixed(1) + " per 100 km, trip " + trip.total.km.toFixed(2) + " km");
            }
        }

        if (now - state.drawn >= DRAW_MS && get("display") !== "gauges" && !ACEUIAppLoader.hudHidden()) {
            state.drawn = now;
            draw(state);
        }

        if (now - state.saved >= SAVE_MS) {
            state.saved = now;
            save();
        }
    };

    // ---- lifecycle ---------------------------------------------------------------

    const attach = function (root) {
        const state = create(root);

        if (!trip.restored) { restoreSoon(); }

        // the gauges are a second thing to drag, with a place of their own
        const second = ACEUIAppLoader.dom.div({});

        second.id = NAME + "-gauges";
        root.parentNode.appendChild(second);
        state.gauges = GAUGES.create(second, get);
        state.gaugePanel = ACEUIAppLoader.panel.attach(second, {
            hudId: me.hudId + "_gauges", storageKey: me.key("gauges.pos"), log: me.log,
            onSaved: function (pos) { if (state.percar) { state.percar.moved(pos, "gauges"); } },
            onRightClick: function () { return ACEUIAppLoader.settings.rightClick(NAME, second); }
        });
        wanted.sweep = function () { state.gauges.sweep(Date.now()); };

        state.ui = me.panel(root, function (now) {
            ACEUIAppLoader.panel.update(state.gaugePanel, now);
            tick(state);

            if (get("display") !== "window" && !ACEUIAppLoader.hudHidden()) { state.gauges.frame(Date.now(), gaugeReadings); }
        }, {
            onSaved: function (pos) { if (state.percar) { state.percar.moved(pos); } }
        });
        state.scale = me.scale(root, { min: 0.6, max: 2, step: 0.1 });
        state.percar = percar ? percar.make({
            me: me, name: NAME, keys: perCarKeys(), root: root, panel: function () { return state.ui; },
            others: [{ key: "gauges", root: second, panel: function () { return state.gaugePanel; } }]
        }) : null;
        wanted.forget = function () { if (state.percar && state.percar.forget()) { me.log("this car uses the shared layout again"); } };
        state.off = [
            ACEUIAppLoader.settings.onChange(NAME, function (key) {
                if (state.percar) { state.percar.changed(key); }

                if (key === "page" || key === "per_car") { return; }

                dress(state);
                dressGauges(state);
            }),
            ACEUIAppLoader.dom.on(state.reset, "click", function (event) {
                if (!ACEUIAppLoader.otherButton(event)) { restart("button"); state.drawn = 0; }
            }),
            ACEUIAppLoader.keys.bind(function () { return get("resetKey"); }, function () { restart("key"); state.drawn = 0; })
        ];
        dress(state);
        dressGauges(state);

        return state;
    };

    const detach = function (state) {
        state.off.forEach(function (off) { if (typeof off === "function") { off(); } });
        if (state.percar) { state.percar.stop(); }

        state.scale.stop();
        state.ui.stop();
        wanted.sweep = null;
        wanted.forget = null;
        ACEUIAppLoader.panel.detach(state.gaugePanel);

        if (state.gauges.root.parentNode) { state.gauges.root.parentNode.removeChild(state.gauges.root); }

        trip.last = null;
        trip.ignition = null;
        save();
    };

    // the other pages only note the mileage (mileage.js); the trip computer itself is on the HUD
    if (ACEUIAppLoader.page !== ACEUIAppLoader.HUD_PAGE) { return; }

    me.mount(attach, detach);
    me.toggle(function () { return get("toggleKey"); });
}());
