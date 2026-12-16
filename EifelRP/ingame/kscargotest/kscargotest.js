/*
 * KS Cargo Test -- can one fitted part show the right cargo out of several, in the car you are in? A test, not a feature.
 *
 * Needs the MX-5 with the package of tools/make_cargo_pick.py and its part "Cargo: All Loads" fitted.
 *
 * SHOW / HIDE flips the game's "DRS open" switch, with the same request the in-car menu uses for traction
 * control. The MX-5 has no DRS, so nothing else uses that switch there. The app asks the game for nothing else.
 *
 * Which object it is follows the game's "Optional Animation 1" key, one further with every press. A page
 * can't press a key and can't see which object is up, so this app counts: it says how often to press,
 * on the screen for you and in the log for tools/cargo_key.py, which can press it for you. The game starts
 * with the first object when it loads the car. If the count is off, tap the object you see instead.
 *
 * Only while you stand still in single player free roam. Lines in the game's log start with KSCARGO.
 * See research/cargo_without_swap.md.
 */
(function () {
    const me = ACEUIAppLoader.app("kscargotest");

    const LOOK_EVERY_MS = 100;
    const SURE_AFTER_MS = 3000; // the page fills in over its first moments
    const STILL_KMH = 1;
    const RETRY_AFTER_MS = 1500;
    const MAX_TRIES = 3;
    const MOVED_AFTER_MS = 600; // the part needs a quarter of a second to come up or go down
    const OBJECTS = ["Cardboard Box", "Oil Case", "Slick Tire", "Drum Kit", "Espresso Crate"]; // PICKS in make_cargo_pick.py

    const say = function (text) { console.log("KSCARGO " + text); };

    // ---- where we are ----

    const slow = function () { return (window.ModelCurrentCar && window.ModelCurrentCar.low_frequency) || {}; };

    const isOn = function () { return Boolean(slow().electronics && slow().electronics.is_drs_open); };

    const carId = function () { return String((window.ModelCurrentCar && window.ModelCurrentCar.player_car_id) || ""); };

    const speed = function () { return Math.abs(Number(window.ModelCurrentCar && window.ModelCurrentCar.display_speed_kmh)); };

    /** Why the switch isn't touched here, or "". The same signs as KS Swap Probe; anything missing counts as a server. */
    const refusal = function () {
        const classes = document.body.classList;
        const ui = window.ModelUIState;
        const session = window.ModelUISessionState;
        const flags = window.InSessionFlags;
        const car = window.ModelCurrentCar;
        const roam = window.ModelUIFreeRoamState;

        if (!ui || !session || !flags || !flags.Multiplayer || typeof session.end_session_flag !== "number") { return "the page doesn't say what session this is"; }

        if ((session.end_session_flag & flags.Multiplayer) !== 0 || ui.is_admin !== true || ui.is_spectator) { return "not single player"; }

        if (classes.contains("multiplayer") || classes.contains("disconnected") || !classes.contains("freeroam")) { return "not single player free roam"; }

        if (!car || !car.is_player_car || !carId()) { return "not in your own car"; }

        if (!roam || !roam.activity_data || Number(roam.activity_data.id) !== 0) { return "in an activity"; }

        if (!window.HUD || !window.HUD.MfdClient || !slow().electronics || !slow().electronics_is_modifiable) { return "the page doesn't show the car's electronics"; }

        // on a car with real DRS this is the driver's wing
        return slow().electronics_is_modifiable.is_drs_open || car.is_drs_available ? "this car has DRS" : "";
    };

    const number = function (value, digits) { return Number.isFinite(Number(value)) ? Number(value).toFixed(digits) : "?"; };

    const look = function () {
        const car = window.ModelCurrentCar || {};
        const damage = car.car_damage || {};

        return "car " + carId() + ", switch " + (isOn() ? "on" : "off") + ", damage " + ["front", "rear", "left", "right", "center"].map(function (side) {
            return number(damage["damage_" + side], 3);
        }).join(" ") + ", fuel " + number(car.fuel_liter_current_quantity, 2) + " L";
    };

    // ---- the switch ----

    /** Everything as it is, with only this one value changed. Always a copy: changing the page's own object would look like success. */
    const send = function (state) {
        const values = Object.assign({}, slow().electronics, { __Type: "CarElectronicsValues" });

        state.tries += 1;
        state.sentAt = Date.now();
        values.is_drs_open = state.wanted;

        // an incomplete copy would switch off the ignition or the brake balance
        if (!Number.isFinite(values.brake_bias) || typeof values.is_ignition_on !== "boolean") { say("not asked: the copy of the electronics is incomplete"); return; }

        say("asked for " + (state.wanted ? "on" : "off") + ", try " + state.tries);

        try {
            window.HUD.MfdClient.request("UpdateElectronics", { electronics_values: values }, function () { /* the next look sees the result */ });
        } catch (problem) {
            say("could not ask: " + problem);
        }
    };

    /** Why a tap does nothing right now, or "". */
    const notNow = function (state) {
        if (refusal()) { return refusal(); }

        if (!(speed() < STILL_KMH)) { return "moving"; }

        return state.waiting || Date.now() - state.movedAt < MOVED_AFTER_MS ? "still busy" : "";
    };

    const flip = function (state) {
        const why = notNow(state);

        if (why) { say("tap refused: " + why); return; }

        say("before: " + look() + ", counted " + OBJECTS[state.at]);
        state.wanted = !isOn();
        state.car = carId();
        state.waiting = true;
        state.gone = false;
        state.pressedAt = Date.now();
        state.tries = 0;
        send(state);
    };

    const follow = function (state) {
        if (state.wanted === null) { return; }

        if (carId() !== state.car || refusal()) { say("stopped watching: " + (refusal() || "another car")); state.wanted = null; state.waiting = false; return; }

        state.fastest = Math.max(state.fastest, speed() || 0);

        if (isOn() === state.wanted) {
            if (state.waiting) {
                state.waiting = false;
                state.movedAt = Date.now();
                say((state.wanted ? "on" : "off") + " after " + (Date.now() - state.pressedAt) + " ms: " + look());

                if (!state.wanted) { say("it was on up to " + number(state.fastest, 0) + " km/h, the game put it back " + state.lost + " times"); }

                state.fastest = 0;
                state.lost = 0;
            }

            return;
        }

        if (!state.waiting) {
            if (!state.gone) {
                state.gone = true;
                state.lost += 1;
                say("the game put it back at " + number(speed(), 0) + " km/h");
            }

            if (!(speed() < STILL_KMH)) { return; } // asked again at the next stop, never while moving

            state.gone = false;
            state.waiting = true;
            state.pressedAt = Date.now();
            state.tries = 0;
            send(state);
        } else if (Date.now() - state.sentAt >= RETRY_AFTER_MS) {
            if (state.tries < MAX_TRIES && speed() < STILL_KMH) { send(state); return; }

            say("the game did not take it: " + look());
            state.wanted = null;
            state.waiting = false;
        }
    };

    // ---- the object ----

    const pressesTo = function (state, index) { return (index - state.at + OBJECTS.length) % OBJECTS.length; };

    /** Hidden: pick this object. Showing: "this is the one I see", which puts the count right. */
    const choose = function (state, index) {
        const why = notNow(state);

        if (why) { say("tap refused: " + why); return; }

        if (isOn()) {
            say((index === state.at ? "right: " : "wrong: ") + "counted " + OBJECTS[state.at] + ", seen " + OBJECTS[index]);
            state.owed = 0;
        } else {
            state.owed = pressesTo(state, index);
            say("key " + state.owed + " times, from " + OBJECTS[state.at] + " to " + OBJECTS[index]); // cargo_key.py reads this line
        }

        state.at = index;
    };

    const advice = function (state) {
        if (isOn()) { return "This should be: " + OBJECTS[state.at] + ". Is it another one? Tap the one you see."; }

        return state.owed ? "Now press the Optional Animation 1 key " + state.owed + (state.owed === 1 ? " time" : " times") + ", then SHOW." : "Picked: " + OBJECTS[state.at] + ". Pick another one or SHOW.";
    };

    const tick = function (state) {
        follow(state);

        const why = refusal();

        state.sureSince = why ? 0 : state.sureSince || Date.now();
        state.panel.style.display = !why && !state.waiting && speed() < STILL_KMH && Date.now() - state.sureSince >= SURE_AFTER_MS ? "block" : "none";
        state.main.textContent = (isOn() ? "HIDE" : "SHOW") + " CARGO TEST (EIFELRP)";
        state.text.textContent = advice(state);

        if (!why && carId() !== state.counted) {
            // a car that was just loaded starts with the first object
            state.counted = carId();
            state.at = 0;
            state.owed = 0;
            say("counting from " + OBJECTS[0]);
        }

        // once per reason, so a missing button explains itself in the log
        if (why !== state.why) { state.why = why; say(why ? "buttons hidden: " + why : "ready: " + look()); }
    };

    const add = function (parent, style, text, tap) {
        const node = document.createElement("div");

        node.style.cssText = style;
        node.textContent = text;

        if (tap) { node.addEventListener("click", function (event) { event.stopPropagation(); tap(); }); }

        parent.appendChild(node);

        return node;
    };

    const attach = function () {
        const button = "display:inline-block;margin:0.3rem;padding:0.5rem 1rem;background-color:rgba(70,90,120,0.9);border-radius:0.4rem;pointer-events:auto;cursor:pointer;";
        const state = { wanted: null, car: "", waiting: false, gone: false, pressedAt: 0, sentAt: 0, movedAt: 0, tries: 0, lost: 0, fastest: 0, sureSince: 0, why: null, timer: 0, at: 0, owed: 0, counted: "" };

        state.panel = add(document.body, "position:fixed;bottom:9rem;left:50%;transform:translateX(-50%);z-index:9000;padding:0.6rem 1.2rem;text-align:center;"
            + "font-size:1.1rem;color:#fff;background-color:rgba(12,16,22,0.92);border-radius:0.4rem;pointer-events:auto;", "");
        state.panel.style.display = "none";
        state.text = add(state.panel, "margin:0.3rem;", "");
        OBJECTS.forEach(function (name, index) { add(state.panel, button, name, function () { choose(state, index); }); });
        state.main = add(state.panel, button, "", function () { flip(state); });
        state.timer = window.setInterval(function () { tick(state); }, LOOK_EVERY_MS);

        return state;
    };

    const detach = function (state) {
        window.clearInterval(state.timer);
        state.panel.remove();
    };

    me.mount(attach, detach);
}());
