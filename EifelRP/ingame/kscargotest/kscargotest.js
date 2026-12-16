/*
 * KS Cargo Test -- can cargo appear in the car you are in, without changing the car? A test, not a feature.
 *
 * Needs the MX-5 with the package of tools/make_cargo_switch.py and its cardboard box fitted. The
 * box then hangs on a small animation that follows the game's "DRS open" switch, the way Kunos moves
 * the wing flap of two of their cars. The MX-5 has no DRS, so nothing else uses that switch there.
 * One button, while you stand still in single player free roam, flips it with the same request the
 * in-car menu uses for traction control. It asks the game for nothing else.
 *
 * Lines in the game's log start with KSCARGO. See research/cargo_without_swap.md.
 */
(function () {
    const me = ACEUIAppLoader.app("kscargotest");

    const LOOK_EVERY_MS = 100;
    const SURE_AFTER_MS = 3000; // the page fills in over its first moments
    const STILL_KMH = 1;
    const RETRY_AFTER_MS = 1500;
    const MAX_TRIES = 3;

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

    const press = function (state) {
        const why = refusal() || (speed() < STILL_KMH ? "" : "moving");

        if (why || state.waiting) { say("press refused: " + (why || "still busy")); return; }

        say("before: " + look());
        state.wanted = !isOn();
        state.car = carId();
        state.waiting = true;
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
                say((state.wanted ? "on" : "off") + " after " + (Date.now() - state.pressedAt) + " ms: " + look());

                if (!state.wanted) { say("it was on up to " + number(state.fastest, 0) + " km/h, the game put it back " + state.lost + " times"); }

                state.fastest = 0;
                state.lost = 0;
            }

            return;
        }

        if (!state.waiting) {
            state.lost += 1;
            state.waiting = true;
            state.pressedAt = Date.now();
            state.tries = 0;
            say("the game put it back at " + number(speed(), 0) + " km/h");
            send(state);
        } else if (Date.now() - state.sentAt >= RETRY_AFTER_MS) {
            if (state.tries < MAX_TRIES) { send(state); return; }

            say("the game did not take it: " + look());
            state.wanted = null;
            state.waiting = false;
        }
    };

    const tick = function (state) {
        follow(state);

        const why = refusal();

        state.sureSince = why ? 0 : state.sureSince || Date.now();
        state.button.style.display = !why && !state.waiting && speed() < STILL_KMH && Date.now() - state.sureSince >= SURE_AFTER_MS ? "block" : "none";
        state.button.textContent = (isOn() ? "UNLOAD" : "LOAD") + " CARGO TEST (EIFELRP)";

        // once per reason, so a missing button explains itself in the log
        if (why !== state.why) { state.why = why; say(why ? "button hidden: " + why : "ready: " + look()); }
    };

    const attach = function () {
        const button = document.createElement("div");
        const state = { button: button, wanted: null, car: "", waiting: false, pressedAt: 0, sentAt: 0, tries: 0, lost: 0, fastest: 0, sureSince: 0, why: null, timer: 0 };

        button.style.cssText = "position:fixed;bottom:9rem;left:50%;transform:translateX(-50%);z-index:9000;padding:0.6rem 1.2rem;"
            + "font-size:1.1rem;color:#fff;background-color:rgba(12,16,22,0.92);border-radius:0.4rem;pointer-events:auto;cursor:pointer;";
        button.style.display = "none";
        button.addEventListener("click", function (event) { event.stopPropagation(); press(state); });
        document.body.appendChild(button);
        state.timer = window.setInterval(function () { tick(state); }, LOOK_EVERY_MS);

        return state;
    };

    const detach = function (state) {
        window.clearInterval(state.timer);
        state.button.remove();
    };

    me.mount(attach, detach);
}());
