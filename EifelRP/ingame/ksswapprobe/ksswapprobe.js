/*
 * KS Swap Probe -- can the car be changed on the road, away from a garage? A test, not a feature.
 *
 * Adds one button while you stand still in single player free roam. A press asks the game for the
 * saved cars and changes to the next saved car of the same model, with the same request the free
 * roam garage uses. Then it logs where the new car stands and its fuel, damage, tires and engine.
 * The page doesn't know tire wear: tools/swap_record.py reads that on the PC during the same test.
 *
 * It never buys, sells, deletes or saves a car: the only requests here are the two questions and
 * the change itself. Choosing a car makes it the game's current car, as it does in the garage.
 * Lines in the game's log start with KSSWAP. See research/cargo_visible.md.
 */
(function () {
    const me = ACEUIAppLoader.app("ksswapprobe");

    const MEMORY = "ks-swap-probe";
    const SPACE = "CarSelectionClient";
    const MODE = "ClientCommandsMode_SINGLEPLAYER";
    const OWNED = "CarSelectionOwnerShipState_OWNED";
    const ANSWER_MS = 4000;
    const LOOK_EVERY_MS = 100;
    const SURE_AFTER_MS = 3000; // the page fills in over its first moments
    const STILL_KMH = 1;
    const GIVE_UP_MS = 20000;
    const LOOKS_AFTER_MS = [0, 2000, 5000, 10000]; // after the new car is seen
    const PAUSE_MS = 15000; // between two presses

    const say = function (text) { console.log("KSSWAP " + text); };

    // ---- the swap in progress: {at, from, seen, looks}. Kept, because the page may reload ----

    const recall = function () {
        try { return JSON.parse(localStorage.getItem(MEMORY)) || null; } catch (ignore) { return null; }
    };

    const remember = function (swap) {
        if (swap) { localStorage.setItem(MEMORY, JSON.stringify(swap)); } else { localStorage.removeItem(MEMORY); }
    };

    // ---- where we are ----

    /** Why a swap isn't allowed here, or "". The same signs as KS Weight; anything missing counts as a server. */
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

        // the game's own pages don't change the car during a garage visit, race or time attack either
        if (!roam || !roam.activity_data || Number(roam.activity_data.id) !== 0) { return "in an activity"; }

        return Math.abs(Number(car.display_speed_kmh)) < STILL_KMH ? "" : "moving";
    };

    const carId = function () { return String((window.ModelCurrentCar && window.ModelCurrentCar.player_car_id) || ""); };

    const number = function (value, digits) { return Number.isFinite(Number(value)) ? Number(value).toFixed(digits) : "?"; };

    const damage = function (state) {
        return ["front", "rear", "left", "right", "center", "suspension_lf", "suspension_rf", "suspension_lr", "suspension_rr"].map(function (side) {
            return state ? number(state["damage_" + side], 2) : "?";
        }).join(" ");
    };

    /** Pressure and temperature of one tire. Cold, fresh numbers after the change mean new tires. */
    const tire = function (state) { return state ? number(state.tyre_pression, 2) + "/" + number(state.tyre_temperature_c, 0) : "?"; };

    /** x and y are fractions of the game's map. The game's own log has the new spot in metres. */
    const look = function (label) {
        const car = window.ModelCurrentCar || {};

        say(label + ": car " + carId() + ", map " + number(car.coord_x, 6) + " " + number(car.coord_y, 6)
            + ", compass " + number(car.car_compass, 1) + ", fuel " + number(car.fuel_liter_current_quantity, 2) + " L"
            + ", engine " + (car.is_engine_running ? "on" : "off") + ", water " + number(car.water_temperature_c, 0) + " C, rpm " + number(car.rpm, 0) + ", gear " + car.gear + ", total " + number(car.total_km, 0) + " km"
            + ", damage " + damage(car.car_damage)
            + ", tires " + [car.tyre_lf, car.tyre_rf, car.tyre_lr, car.tyre_rr].map(tire).join(" "));
    };

    // ---- asking ----

    /** One request. Gives the answer, or null when the game stays silent. */
    const ask = function (name, payload) {
        return new Promise(function (resolve) {
            const asked = Date.now();
            let done = false;

            const end = function (answer, text) {
                if (done) { return; }

                done = true;
                say(name + " -> " + text);
                resolve(answer);
            };

            window.setTimeout(function () { end(null, "NO ANSWER in " + ANSWER_MS + " ms"); }, ANSWER_MS);

            try {
                window.ksUI.request(SPACE, name, function (answer) {
                    end(answer || {}, "ANSWER " + (answer && answer.response) + " after " + (Date.now() - asked) + " ms");
                }, payload);
            } catch (problem) {
                end(null, "could not ask: " + problem);
            }
        });
    };

    const good = function (answer) { return Boolean(answer) && /_OK$/.test(String(answer.response)); };

    /** The next saved car of the same model, so a second press goes back when there are two. */
    const nextCar = function (list, current) {
        const same = [];

        for (let i = 0; list && i < list.length; i += 1) {
            if (list[i].name === current.name && list[i].ownership_state === OWNED) { same.push(list[i]); }
        }

        same.sort(function (a, b) { return String(a.car_guid) < String(b.car_guid) ? -1 : 1; });

        const at = same.map(function (model) { return String(model.car_guid); }).indexOf(String(current.car_guid));

        say(same.length + " saved cars of " + current.name + ", now in number " + (at + 1));

        return at >= 0 && same.length > 1 ? same[(at + 1) % same.length] : null;
    };

    const swap = async function (state) {
        const now = await ask("CurrentCar", { mode: MODE });

        if (!good(now) || !now.model) { state.tell("The game didn't answer. Look in the log."); return; }

        const owned = await ask("Models", { mode: MODE, state: OWNED });

        if (!good(owned)) { state.tell("The game didn't answer. Look in the log."); return; }

        const target = nextCar(owned.car_model, now.model);

        if (!target) { state.tell("You need two saved cars of this model."); return; }

        const why = refusal();

        if (why || state.closed) { say("not sent: " + (why || "switched off")); state.tell("Not now: " + why); return; }

        look("before");
        say("changing from " + now.model.car_guid + " to " + target.car_guid);
        remember({ at: Date.now(), from: carId(), seen: 0, looks: 0 });

        const answer = await ask("SetCurrentCar", { mode: MODE, model: target });

        if (answer && !good(answer)) { remember(null); state.tell("The game refused the change."); }
    };

    const press = function (state) {
        const why = refusal();

        if (state.busy || recall() || Date.now() - state.pressedAt < PAUSE_MS) { return; }

        say("pressed" + (why ? ", refused: " + why : ""));

        if (why) { state.tell("Not now: " + why); return; }

        state.busy = true;
        state.pressedAt = Date.now();
        state.tell("Changing car. Don't drive yet.");
        swap(state).catch(function (problem) { say("stopped: " + problem); }).then(function () { state.busy = false; });
    };

    // ---- watching ----

    const follow = function (state, going) {
        const car = carId();

        if (!going.seen) {
            if (car && car !== going.from) {
                going.seen = Date.now();
                say("new car after " + (going.seen - going.at) + " ms");
                remember(going);
            } else if (Date.now() - going.at > GIVE_UP_MS) {
                look("no other car after " + GIVE_UP_MS + " ms");
                remember(null);
                state.tell("The car did not change.");
            }

            return;
        }

        if (Date.now() - going.seen < LOOKS_AFTER_MS[going.looks]) { return; }

        look("after " + LOOKS_AFTER_MS[going.looks] + " ms");
        going.looks += 1;

        if (going.looks < LOOKS_AFTER_MS.length) { remember(going); return; }

        remember(null);
        say("end");
        state.tell("Swap test done. You can drive.");
    };

    const tick = function (state) {
        const going = recall();

        if (going) { follow(state, going); }

        const why = refusal();

        if (why && why !== "moving") { state.sureSince = 0; } else { state.sureSince = state.sureSince || Date.now(); }

        const ready = !why && !going && !state.busy && Date.now() - state.sureSince >= SURE_AFTER_MS && Date.now() - state.pressedAt >= PAUSE_MS;

        state.button.style.display = ready ? "block" : "none";

        // once per reason, so a missing button explains itself in the log
        if (why !== state.why) { state.why = why; say(why ? "button hidden: " + why : "standing still, button allowed"); }
    };

    const box = function (bottom) {
        const node = document.createElement("div");

        node.style.cssText = "position:fixed;bottom:" + bottom + ";left:50%;transform:translateX(-50%);z-index:9000;padding:0.6rem 1.2rem;"
            + "font-size:1.1rem;color:#fff;background-color:rgba(12,16,22,0.92);border-radius:0.4rem;pointer-events:auto;";
        node.style.display = "none";
        document.body.appendChild(node);

        return node;
    };

    const attach = function () {
        const state = { button: box("9rem"), note: box("6rem"), busy: false, closed: false, pressedAt: 0, sureSince: 0, why: null, timer: 0, noteTimer: 0 };

        state.tell = function (text) {
            window.clearTimeout(state.noteTimer);
            state.note.textContent = text;
            state.note.style.display = "block";
            state.noteTimer = window.setTimeout(function () { state.note.style.display = "none"; }, 8000);
        };

        state.button.textContent = "SWAP TEST (EIFELRP)";
        state.button.style.cursor = "pointer";
        state.button.addEventListener("click", function (event) { event.stopPropagation(); press(state); });

        const going = recall();

        if (going && !(Date.now() - going.at < 2 * GIVE_UP_MS)) { remember(null); }

        state.timer = window.setInterval(function () { tick(state); }, LOOK_EVERY_MS);

        return state;
    };

    const detach = function (state) {
        state.closed = true;
        window.clearInterval(state.timer);
        window.clearTimeout(state.noteTimer);
        state.button.remove();
        state.note.remove();
    };

    me.mount(attach, detach);
}());
