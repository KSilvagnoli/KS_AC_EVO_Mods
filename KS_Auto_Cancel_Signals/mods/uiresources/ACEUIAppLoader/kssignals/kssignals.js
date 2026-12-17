/*
 * KS Auto Cancel Signals -- switches the turn signal off after the turn, as a real car does.
 *
 * How a real one works: a cam on the steering column arms once the wheel has turned far enough
 * the way you are signalling, and knocks the lever back on the way to straight. Published
 * figures: the lever releases about 30 degrees before centre (US 2015/0336505), after roughly
 * 40 degrees of turning back (US 8,565,978 gives 36 to 44). So, as a default, the signal arms at
 * 70 degrees and cancels at 30. A lane change or a gentle bend never arms it, like in real life.
 *
 * The signal is switched off with the same request the game's own in-car menu sends.
 *
 * While driving, the game's UI does not say which car you are in, but the menus do. So the app
 * also runs on the menu pages, only to note the selected car for the HUD.
 */
(function () {
    const me = ACEUIAppLoader.app("kssignals");

    /** Cars whose real indicators do not cancel themselves, by the name the game shows. */
    const MANUAL_CARS = [
        // Caterham Owners Handbook, All Models: "Left-Off-Right (not self-cancelling)"
        { match: /caterham/i, label: "Caterham" }
    ];

    const SIDES = [
        { key: "direction_light_left", sign: -1, label: "left" },
        { key: "direction_light_right", sign: 1, label: "right" }
    ];

    const CHECK_EVERY_MS = 50;
    const RETRY_AFTER_MS = 500;
    const MAX_TRIES = 3;

    ACEUIAppLoader.settings.define("kssignals", [
        {
            key: "arm", type: "range", label: "Arm after turning the wheel (degrees)", value: 70, min: 30, max: 180, step: 5, unit: "deg", digits: 0,
            hint: "How far you turn before the signal can switch off. If it goes off when you change lanes, raise this."
        },
        {
            key: "cancel", type: "range", label: "Cancel when this close to straight (degrees)", value: 30, min: 0, max: 90, step: 5, unit: "deg", digits: 0,
            hint: "How straight the wheel has to be again. If the signal stays on after a turn, raise this."
        },
        {
            key: "manual", type: "toggle", label: "Leave cars alone that do not self-cancel in real life", value: true,
            hint: "Some cars have a plain switch, like the Caterham. There you switch the signal off yourself."
        }
    ], { width: "26rem", hints: "footer" });

    const setting = function (key) {
        return ACEUIAppLoader.settings.get("kssignals", key);
    };

    /** Steering wheel angle in degrees, right positive. `car_steer_lock` is the full lock-to-lock range. */
    const wheelAngle = function (car) {
        if (car.car_steer_lock > 0) { return car.steering_percent * car.car_steer_lock / 2; }

        return Math.abs(car.steer_degrees || 0) * (car.steering_percent < 0 ? -1 : 1);
    };

    const CAR_KEY = "kssignals-car";
    const NOTE_CAR_EVERY_MS = 500;

    const selectedCar = function () {
        const model = window.CurrentCar ? window.CurrentCar.model : null;

        return model && model.name ? model.name + " " + (model.display_name || "") : "";
    };

    const noteCar = function (state) {
        const name = selectedCar();

        if (!name || name === state.name) { return; }

        state.name = name;

        try { localStorage.setItem(CAR_KEY, name); } catch (ignore) { /* no storage on this page */ }

        me.log("car: " + name);
    };

    const carName = function () {
        try { return selectedCar() || localStorage.getItem(CAR_KEY) || ""; } catch (ignore) { return ""; }
    };

    const isManualCar = function (name) {
        return MANUAL_CARS.some(function (entry) { return entry.match.test(name); });
    };

    /**
     * Every other light goes back exactly as it is now. First with a copy; should the game not take
     * that, with its own object, as its in-car menu does.
     */
    const switchOff = function (current, side, firstTry) {
        const lights = firstTry ? Object.assign({}, current, { __Type: "CarInstrumentationValues" }) : current;

        lights[side.key] = false;
        window.HUD.MfdClient.request("UpdateInstrumentation", { instrumentation_values: lights }, function () { /* the next check sees the result */ });
    };

    const forget = function (state) {
        state.side = null;
        state.armed = false;
        state.peak = 0;
        state.tries = 0;
    };

    const check = function (state) {
        const car = window.ModelCurrentCar;
        const lights = car && car.is_player_car && car.low_frequency ? car.low_frequency.instrumentation : null;

        if (!lights || lights.warning_lights || !window.HUD || !window.HUD.MfdClient) { forget(state); return; }

        const side = SIDES.filter(function (one) { return lights[one.key]; })[0] || null;

        if (side !== state.side) {
            forget(state);
            state.side = side;

            if (side) { state.name = carName(); }
        }

        if (!side || (setting("manual") && isManualCar(state.name))) { return; }

        const turned = wheelAngle(car) * side.sign;

        state.peak = Math.max(state.peak, turned);

        if (turned >= Math.max(setting("arm"), setting("cancel") + 5)) { state.armed = true; }

        if (!state.armed || turned > setting("cancel")) { return; }

        const now = Date.now();

        if (now - state.sentAt < RETRY_AFTER_MS || state.tries > MAX_TRIES) { return; }

        state.sentAt = now;
        state.tries += 1;

        if (state.tries > MAX_TRIES) { me.log("the game did not switch the " + side.label + " signal off"); return; }

        if (state.tries === 1) {
            me.log(side.label + " signal off: wheel reached " + Math.round(state.peak) + ", back at " + Math.round(turned)
                + " (range " + car.car_steer_lock + ", game says " + car.steer_degrees + ") " + state.name);
        }

        switchOff(lights, side, state.tries === 1);
    };

    const attach = function () {
        const state = { side: null, armed: false, peak: 0, tries: 0, sentAt: 0, name: "", timer: 0 };

        if (ACEUIAppLoader.page !== ACEUIAppLoader.HUD_PAGE) {
            state.timer = window.setInterval(function () { noteCar(state); }, NOTE_CAR_EVERY_MS);

            return state;
        }

        state.timer = window.setInterval(function () { check(state); }, CHECK_EVERY_MS);
        me.log("on, car: " + (carName() || "unknown"));

        return state;
    };

    const detach = function (state) {
        window.clearInterval(state.timer);
    };

    me.mount(attach, detach);
}());
