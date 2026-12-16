/*
 * KS Weight -- makes the car as heavy as the load EifelRP says is in it. Single player only.
 *
 * In single player the game runs its own small server, which takes "/ballast <car number> <kg>"
 * through the normal chat request. On any other server that command belongs to the server's
 * admins, so nothing is sent unless every sign the page has says this is single player free roam.
 *
 * The wanted weight arrives in weight.json beside this script. Replacing a file while the game
 * reads it can crash the game, so reads start only in the first 40 ms of every 250 ms and EifelRP
 * writes around the middle. EifelRP repeats the message while something is on board: an old
 * message means EifelRP is closed, and the weight comes off.
 *
 * The game keeps the weight until it builds the car again: a new session or another car. Each
 * weight is sent once while driving and once in the garage, and again after the car may have
 * been rebuilt. Lines in the game's log start with KSWEIGHT.
 */
(function () {
    const me = ACEUIAppLoader.app("ksweight");

    const FILE = "weight.json";
    const MEMORY = "ks-weight-sent";
    const DRIVING = "hud.html";
    const MENU = "ingame.html";
    const GARAGE = "garage-freeroam/main";
    const PICK_CAR = "garage-freeroam/vehicleselection";
    const CAR_NUMBER = 0; // the player, in single player
    const MAX_KG = 100; // what the game's command takes
    const LOOK_EVERY_MS = 500;
    const READ_EVERY_MS = 1000;
    const PERIOD_MS = 250;
    const SLOT_MS = 40;
    const OLD_AFTER_MS = 20000;
    const SURE_AFTER_MS = 3000; // the page fills in over its first moments

    const page = ACEUIAppLoader.page;

    const say = function (text) { console.log("KSWEIGHT " + text); };

    // ---- what was sent in this session: {kg, car, driving, garage} ----

    const recall = function () {
        try { return JSON.parse(localStorage.getItem(MEMORY)) || null; } catch (ignore) { return null; }
    };

    const remember = function (sent) { localStorage.setItem(MEMORY, JSON.stringify(sent)); };

    // ---- where we are ----

    const path = function () { return window.ModelMenuState ? window.ModelMenuState.path : ""; };

    /** "driving", "garage", or "" anywhere else. */
    const place = function () {
        if (page === DRIVING) { return "driving"; }

        return page === MENU && path() === GARAGE ? "garage" : "";
    };

    /** Every sign has to say single player free roam. Anything missing counts as a server. */
    const singlePlayer = function () {
        const classes = document.body.classList;
        const ui = window.ModelUIState;
        const session = window.ModelUISessionState;
        const flags = window.InSessionFlags;

        if (!ui || !session || !flags || !flags.Multiplayer || typeof session.end_session_flag !== "number") { return false; }

        if ((session.end_session_flag & flags.Multiplayer) !== 0 || ui.is_admin !== true || ui.is_spectator) { return false; }

        if (classes.contains("multiplayer") || classes.contains("disconnected") || !classes.contains("freeroam")) { return false; }

        return page === DRIVING ? Boolean(window.ModelCurrentCar && window.ModelCurrentCar.is_player_car) : classes.contains("singleplayer");
    };

    const carId = function () { return String((window.ModelCurrentCar && window.ModelCurrentCar.player_car_id) || ""); };

    // ---- weight.json ----

    const read = function (state) {
        if (state.reading || Date.now() - state.readAt < READ_EVERY_MS) { return; }

        state.reading = true;

        const done = function () { state.reading = false; state.readAt = Date.now(); };

        const waitForSlot = function () {
            if (state.closed) { return; }

            const phase = Date.now() % PERIOD_MS;

            if (phase >= SLOT_MS) { window.setTimeout(waitForSlot, PERIOD_MS + 1 - phase); return; }

            const request = new XMLHttpRequest();

            request.open("GET", me.base + FILE, true);

            request.onload = function () {
                done();

                try {
                    const data = JSON.parse(request.responseText);

                    if (data && Number.isFinite(data.kg) && Number.isFinite(data.at)) { state.message = data; }
                } catch (ignore) { /* not there yet */ }
            };

            request.onerror = done;
            request.send();
        };

        waitForSlot();
    };

    /** Whole kilos to carry, or null while that isn't known yet. */
    const wanted = function (state) {
        const message = state.message;

        if (!message) { return Date.now() - state.openedAt > OLD_AFTER_MS ? 0 : null; }

        if (Math.abs(Date.now() - message.at) > OLD_AFTER_MS) { return 0; }

        return Math.max(0, Math.min(MAX_KG, Math.round(message.kg)));
    };

    // ---- sending ----

    const send = function (kg, where, sent, car) {
        if (!singlePlayer()) { return; }

        const same = sent && sent.kg === kg && (!car || !sent.car || sent.car === car);
        const next = { kg: kg, car: car || (sent ? sent.car : ""), driving: Boolean(same && sent.driving), garage: Boolean(same && sent.garage) };

        next[where] = true;
        remember(next);
        window.ksUI.requestNoResponse("GameMode", "SendChatMessage", { message: "/ballast " + CAR_NUMBER + " " + kg, type: "UINormal" });
        say("sent " + kg + " kg, " + where);
    };

    const look = function (state) {
        if (page === MENU && path() === PICK_CAR) {
            const before = recall();

            if (before) { before.driving = false; before.garage = false; remember(before); }
        }

        const where = place();

        if (!where || !singlePlayer()) { state.sureSince = 0; return; }

        state.sureSince = state.sureSince || Date.now();
        read(state);

        const kg = wanted(state);

        if (kg === null || Date.now() - state.sureSince < SURE_AFTER_MS) { return; }

        const sent = recall();
        const car = carId();

        // a car that never got any weight has none to take off
        if (!sent && kg === 0) { return; }

        if (sent && sent.kg === kg && sent[where] && (!car || !sent.car || sent.car === car)) { return; }

        send(kg, where, sent, car);
    };

    const attach = function () {
        const state = { message: null, reading: false, readAt: 0, sureSince: 0, openedAt: Date.now(), closed: false, timer: 0, listener: null };

        // these pages end the session, and the weight goes with it
        if (page !== DRIVING && page !== MENU) {
            localStorage.removeItem(MEMORY);

            return state;
        }

        state.listener = window.engine.on("UIChatMessage", function (data) {
            const text = String((data && data.msg_text) || "");

            // other people's chat stays out of the log; the answer holds a BigInt, so only its text is used
            if (singlePlayer() && /ballast/i.test(text)) { say("game: " + text); }
        });

        state.timer = window.setInterval(function () { look(state); }, LOOK_EVERY_MS);

        return state;
    };

    /** Switched off in the app drawer: the weight comes off too. */
    const detach = function (state) {
        const sent = recall();
        const where = place();

        state.closed = true;
        window.clearInterval(state.timer);

        if (state.listener) { state.listener.clear(); }

        if (sent && sent.kg > 0 && where) { send(0, where, sent, carId()); }
    };

    me.mount(attach, detach);
}());
