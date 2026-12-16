/*
 * KS Weight Probe -- a test, not a feature. Asks the game to put 80 kg of ballast on the car.
 *
 * In single player the game runs its own small server, and that server takes the admin command
 * "/ballast <car number> <kg>" through the game's normal chat request. The chat box is hidden in
 * single player, so this sends the same request from a button in the free roam garage.
 *
 * Nothing is sent until a button is pressed, and never on an online server. Everything sent and
 * everything that comes back goes to the game's log on lines that start with KSWEIGHT.
 */
(function () {
    const me = ACEUIAppLoader.app("ksweightprobe");

    const GARAGE = "garage-freeroam/main";
    const TEST_KG = 80;
    // the player's car in single player: "onServerChangePlayerCar: car_number: 0" in the log
    const CAR_NUMBER = 0;
    const LOOK_EVERY_MS = 500;
    const ANSWER_WAIT_MS = 3000;

    const BOX = "position:fixed;top:2.5rem;left:50%;transform:translateX(-50%);z-index:9000;min-width:16rem;max-width:28rem;"
        + "font-family:inherit;color:#fff;background-color:rgba(12,16,22,0.92);border:1px solid rgba(255,255,255,0.22);border-radius:0.4rem;";
    const BUTTON = "padding:0.6rem 0.9rem;font-size:0.9rem;font-weight:700;text-align:center;cursor:pointer;";
    const BACK = "padding:0.5rem 0.9rem;font-size:0.85rem;text-align:center;cursor:pointer;border-top:1px solid rgba(255,255,255,0.12);";
    const NOTE = "padding:0.5rem 0.9rem;font-size:0.78rem;color:#f4c83a;border-top:1px solid rgba(255,255,255,0.12);";

    const el = function (parent, css, text) {
        const node = document.createElement("div");

        node.style.cssText = css;

        if (text) { node.textContent = text; }

        parent.appendChild(node);

        return node;
    };

    const report = function (what, data) { console.log("KSWEIGHT " + what + " " + JSON.stringify(data || {})); };

    const inGarage = function () {
        return Boolean(window.ModelMenuState) && window.ModelMenuState.path === GARAGE;
    };

    /** True only when the game says so in every place it can: unknown counts as online. */
    const singlePlayer = function () {
        const body = document.body.classList;

        return Boolean(window.ModelUISessionState) && Boolean(window.InSessionFlags) && typeof window.IsFlagSet === "function"
            && !window.IsFlagSet(window.InSessionFlags.Multiplayer, window.ModelUISessionState)
            && body.contains("singleplayer") && !body.contains("multiplayer");
    };

    const send = function (state, kg) {
        // asked again at the press: the page may have changed since the panel was drawn
        if (!inGarage() || !singlePlayer()) {
            report("refused", { why: "not in the single player free roam garage" });
            state.message = "Not sent: this only works in single player.";
            state.draw();

            return;
        }

        const payload = { message: "/ballast " + CAR_NUMBER + " " + kg, type: "UINormal" };

        report("request GameModeRequestSendChatMessage", payload);
        state.answers = 0;
        window.ksUI.requestNoResponse("GameMode", "SendChatMessage", payload);
        state.message = "Asked for " + kg + " kg. Press Drive, stop on flat road and weigh the car.";
        state.draw();

        window.clearTimeout(state.waiting);
        state.waiting = window.setTimeout(function () {
            report("answers", { kg: kg, count: state.answers });
        }, ANSWER_WAIT_MS);
    };

    const draw = function (state) {
        const here = inGarage();
        const allowed = here && singlePlayer();
        const look = JSON.stringify([here, allowed, state.message]);

        if (look === state.drawn) { return; }

        state.drawn = look;
        state.box.innerHTML = "";
        state.box.style.display = here ? "block" : "none";

        if (!here) { return; }

        if (!allowed) {
            el(state.box, NOTE, "Weight test: only in single player free roam.");

            return;
        }

        el(state.box, BUTTON, "TEST: add " + TEST_KG + " kg to this car").addEventListener("click", function () { send(state, TEST_KG); });
        el(state.box, BACK, "Put the weight back (0 kg)").addEventListener("click", function () { send(state, 0); });

        if (state.message) { el(state.box, NOTE, state.message); }
    };

    const attach = function () {
        const state = { message: "", drawn: "", answers: 0, waiting: 0, timer: 0, listeners: [] };

        state.box = el(document.body, BOX);
        state.box.style.display = "none";
        state.draw = function () { draw(state); };

        // the first is the game's chat line, where its server would answer
        ["UIChatMessage", "GameModeResponseSendChatMessage"].forEach(function (name) {
            state.listeners.push(window.engine.on(name, function (data) {
                // other people's chat stays out of the log
                if (!singlePlayer()) { return; }

                state.answers += 1;
                report("answer " + name, data);
            }));
        });

        state.timer = window.setInterval(state.draw, LOOK_EVERY_MS);

        return state;
    };

    const detach = function (state) {
        window.clearInterval(state.timer);
        window.clearTimeout(state.waiting);
        state.listeners.forEach(function (listener) { listener.clear(); });
        state.box.remove();
    };

    me.mount(attach, detach);
}());
