/*
 * KS Pop-up Headlights -- closes pop-up headlights when you switch the lights off.
 *
 * The game raises them with the lights but leaves them up afterwards. It does have a control to
 * move them by hand ("Retractable Headlights Toggle"), and this app uses the same request as the
 * in-car menu for it. It asks the game which cars have them, so it needs no list of cars.
 *
 * Headlights you raise by hand with the lights off stay up until you lower them.
 */
(function () {
    const me = ACEUIAppLoader.app("kspopups");

    const CHECK_EVERY_MS = 100;
    const RETRY_AFTER_MS = 1500;
    const MAX_TRIES = 3;

    const forget = function (state) {
        state.lit = false;
        state.close = false;
        state.tries = 0;
    };

    const lower = function (current, firstTry) {
        // first with a copy; should the game not take that, with its own object, as its menu does
        const lights = firstTry ? Object.assign({}, current, { __Type: "CarInstrumentationValues" }) : current;

        lights.are_headlights_visible = false;
        window.HUD.MfdClient.request("UpdateInstrumentation", { instrumentation_values: lights }, function () { /* the next check sees the result */ });
    };

    const check = function (state) {
        const car = window.ModelCurrentCar;
        const slow = car && car.is_player_car ? car.low_frequency : null;
        const limits = slow ? slow.instrumentation_max_limit : null;

        if (!slow || !slow.instrumentation || !limits || !limits.are_headlights_visible || !window.HUD || !window.HUD.MfdClient) {
            forget(state);

            return;
        }

        const lights = slow.instrumentation;

        // a flash raises them too, and they go back down after it, unless they were already up
        if (lights.main_light_stage > 0 || (lights.flashing_lights && !state.wasUp)) {
            state.lit = true;
            state.close = false;

            return;
        }

        if (lights.flashing_lights) { return; }

        if (state.lit) {
            forget(state);
            state.close = true;
        }

        state.wasUp = Boolean(lights.are_headlights_visible) && !state.close;

        if (!state.close) { return; }

        if (!lights.are_headlights_visible) { forget(state); return; }

        const now = Date.now();

        if (now - state.sentAt < RETRY_AFTER_MS && state.tries > 0) { return; }

        if (state.tries >= MAX_TRIES) {
            me.log("the game did not lower the headlights");
            forget(state);

            return;
        }

        state.sentAt = now;
        state.tries += 1;

        if (state.tries === 1) { me.log("lights off, lowering the headlights"); }

        lower(lights, state.tries === 1);
    };

    const attach = function () {
        const state = { lit: false, close: false, wasUp: false, tries: 0, sentAt: 0, timer: 0 };

        state.timer = window.setInterval(function () { check(state); }, CHECK_EVERY_MS);
        me.log("on");

        return state;
    };

    const detach = function (state) {
        window.clearInterval(state.timer);
    };

    me.mount(attach, detach);
}());
