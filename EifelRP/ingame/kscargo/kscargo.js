/*
 * KS Cargo -- puts the load of your EifelRP job in the car you are in, without a car swap. Single player only.
 *
 * Needs a car with EifelRP's part "Cargo: All Loads" fitted. One button, LOAD CARGO or UNLOAD CARGO, at
 * the job's own pickup and drop-off while you stand still. EifelRP decides what happens; this app only
 * shows the button and flips one switch of the car: "DRS open", with the same request the in-car menu
 * uses for traction control. The cars with our part have no DRS, so nothing else uses that switch there.
 *
 * EifelRP's answer arrives in cargo.json beside this script. Replacing a file while the game reads it
 * can crash the game, so reads start only in the first 40 ms of every 250 ms and EifelRP writes around
 * the middle. EifelRP repeats the message while there is cargo: an old message means EifelRP is closed,
 * and the cargo goes out at the next stop.
 *
 * What this app sees goes back through the game's log, in lines that start with KSCARGO. The game saves
 * its log in blocks of 4 KB, so each of them is followed by enough empty lines to send it off.
 * See research/cargo_without_swap.md.
 */
(function () {
    const me = ACEUIAppLoader.app("kscargo");

    const FILE = "cargo.json";
    const LOOK_EVERY_MS = 100;
    const READ_EVERY_MS = 1000;
    const PERIOD_MS = 250; // also how often it reads while something is going on
    const SLOT_MS = 40;
    const OLD_AFTER_MS = 20000;
    const SURE_AFTER_MS = 3000; // the page fills in over its first moments
    const STILL_KMH = 1;
    const RETRY_AFTER_MS = 1500;
    const MAX_TRIES = 3; // then not again before the next stop
    const PRESSED_MS = 4000; // how long "Loading..." stands in for an answer
    const FILLER = new Array(901).join(".");
    const FILLER_LINES = 5;

    const say = function (text) { console.log("KSCARGO " + text); };

    /** A line EifelRP has to see now. */
    const tell = function (text) {
        say(text);

        for (let i = 0; i < FILLER_LINES; i += 1) { say(FILLER); }
    };

    // ---- where we are ----

    const slow = function () { return (window.ModelCurrentCar && window.ModelCurrentCar.low_frequency) || {}; };

    const isOn = function () { return Boolean(slow().electronics && slow().electronics.is_drs_open); };

    const carId = function () { return String((window.ModelCurrentCar && window.ModelCurrentCar.player_car_id) || "").replace(/-/g, ""); };

    const still = function () { return Math.abs(Number(window.ModelCurrentCar && window.ModelCurrentCar.display_speed_kmh)) < STILL_KMH; };

    /** Why nothing is touched here, or "". Anything missing counts as a server. */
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

    // ---- cargo.json ----

    /** The message while it counts, or null. A message for another car is none. */
    const message = function (state) {
        const data = state.message;

        return data && Math.abs(Date.now() - data.at) <= OLD_AFTER_MS && data.car === carId() ? data : null;
    };

    const busy = function (state) {
        const now = message(state);

        return state.pressedAt > 0 || Boolean(now && (now.button || now.note || now.on !== isOn()));
    };

    const read = function (state) {
        if (state.reading || Date.now() - state.readAt < (busy(state) ? PERIOD_MS - SLOT_MS : READ_EVERY_MS)) { return; }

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

                    if (!data || !Number.isFinite(data.at) || typeof data.on !== "boolean") { return; }

                    // EifelRP has answered the press
                    if (state.pressedAt && data.button !== state.pressed) { state.pressedAt = 0; }

                    state.message = data;
                } catch (ignore) { /* not there yet */ }
            };

            request.onerror = done;
            request.send();
        };

        waitForSlot();
    };

    /** Should the cargo show? null while that isn't known yet. */
    const wanted = function (state) {
        const now = message(state);

        if (now) { return now.on; }

        // an old message, or none since this page opened: EifelRP is closed. A new one for another car says nothing yet
        const last = state.message ? state.message.at : state.openedAt;

        return Math.abs(Date.now() - last) > OLD_AFTER_MS ? false : null;
    };

    // ---- the switch ----

    const flip = function (state, on) {
        // Always a copy: changing the page's own object would look like success
        const values = Object.assign({}, slow().electronics, { __Type: "CarElectronicsValues" });

        state.tries += 1;
        state.sentAt = Date.now();
        values.is_drs_open = on;

        // an incomplete copy would switch off the ignition or the brake balance
        if (!Number.isFinite(values.brake_bias) || typeof values.is_ignition_on !== "boolean") { say("not asked: the copy of the electronics is incomplete"); return; }

        say("asked for " + (on ? "on" : "off") + ", try " + state.tries);

        try {
            window.HUD.MfdClient.request("UpdateElectronics", { electronics_values: values }, function () { /* the next look sees the result */ });
        } catch (problem) {
            say("could not ask: " + problem);
        }
    };

    const follow = function (state) {
        const on = wanted(state);

        if (on !== state.asked || !still()) { state.asked = on; state.tries = 0; }

        if (on === null || on === isOn() || !still() || state.tries >= MAX_TRIES) { return; }

        if (state.tries === 0 || Date.now() - state.sentAt >= RETRY_AFTER_MS) { flip(state, on); }
    };

    // ---- the button ----

    const press = function (state) {
        const now = message(state);

        if (refusal() || !still() || !now || !now.button || state.pressedAt) { return; }

        state.pressed = now.button;
        state.pressedAt = Date.now();
        tell("press " + now.button + " " + carId());
    };

    const draw = function (state, why) {
        const now = message(state);
        const ready = !why && still() && Date.now() - state.sureSince >= SURE_AFTER_MS;
        const button = now && !state.pressedAt ? now.button : "";
        const note = state.pressedAt ? (state.pressed === "unload" ? "Unloading..." : "Loading...") : now ? String(now.note || "") : "";

        state.button.style.display = ready && button ? "block" : "none";
        state.button.textContent = (button === "unload" ? "UNLOAD" : "LOAD") + " CARGO (EIFELRP)";
        state.note.style.display = ready && !button && note ? "block" : "none";
        state.note.textContent = note;
    };

    const tick = function (state) {
        const why = refusal();

        state.sureSince = why ? 0 : state.sureSince || Date.now();

        if (state.pressedAt && Date.now() - state.pressedAt > PRESSED_MS) { state.pressedAt = 0; }

        if (why) {
            if (why !== state.why) { tell("not ready: " + why); }

            state.why = why;
        } else if (Date.now() - state.sureSince >= SURE_AFTER_MS) {
            const now = isOn() ? "on" : "off";

            if (state.why !== "" || state.car !== carId()) { tell("ready " + carId() + " " + now); } else if (now !== state.now) { tell(now + " " + carId()); }

            state.why = "";
            state.now = now;
            state.car = carId();
            read(state);
            follow(state);
        }

        draw(state, why);
    };

    const add = function (style) {
        const node = document.createElement("div");

        node.style.cssText = "position:fixed;bottom:9rem;left:50%;transform:translateX(-50%);z-index:9000;padding:0.7rem 1.6rem;text-align:center;"
            + "font-size:1.1rem;color:#fff;border-radius:0.4rem;display:none;" + style;
        document.body.appendChild(node);

        return node;
    };

    const attach = function () {
        const state = {
            message: null, reading: false, readAt: 0, openedAt: Date.now(), closed: false, sureSince: 0, timer: 0,
            why: null, car: "", now: "", asked: null, tries: 0, sentAt: 0, pressed: "", pressedAt: 0
        };

        state.button = add("background-color:rgba(70,90,120,0.95);pointer-events:auto;cursor:pointer;");
        state.button.addEventListener("click", function (event) { event.stopPropagation(); press(state); });
        state.note = add("background-color:rgba(12,16,22,0.92);pointer-events:none;");
        state.timer = window.setInterval(function () { tick(state); }, LOOK_EVERY_MS);

        return state;
    };

    /** Switched off in the app drawer: the cargo goes out too, if the car stands still. */
    const detach = function (state) {
        state.closed = true;
        window.clearInterval(state.timer);
        state.button.remove();
        state.note.remove();

        if (!refusal() && isOn() && still()) { flip(state, false); }

        tell("not ready: switched off");
    };

    me.mount(attach, detach);
}());
