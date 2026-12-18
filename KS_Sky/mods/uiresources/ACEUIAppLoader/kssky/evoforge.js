/*
 * KS Sky -- the line to EvoForge.
 *
 * The game's UI cannot change a running sky. EvoForge can, with its own module in the game. KS Sky is
 * only a remote control for it: it writes the order to the game's log, where EvoForge reads it, and
 * reads EvoForge's answer from the small file it keeps for the game's UI. Without EvoForge it does nothing.
 *
 * Lines for EvoForge: "meteo set" (a sky and how long the change takes), "meteo time" and "meteo release".
 */
(function () {
    const TAG = "[EvoForge apps] ";
    const FEED = "evoforge/apps-feed.json";
    const READ_MS = 3000;
    const READ_SOON_MS = 1000;
    const SOON_FOR_MS = 12000;
    const READ_TIMEOUT_MS = 4000;
    /** EvoForge writes its file in the middle of every 250 ms. A read at that moment can crash the game. */
    const SLOT_MS = 250;
    const SLOT_OPEN_MS = 40;
    const SILENT_MS = 70000;            // an answer older than this: EvoForge is closed
    /** The game writes its log in blocks of 4 KB and cuts lines at 2 KB. These push an order out at once. */
    const PUSH_LINES = 3;
    const PUSH_TEXT = new Array(1901).join(".");

    const link = { answer: null, waiting: 0, readAt: 0, soonUntil: 0, asked: 0, pushed: 0 };

    const send = function (line) {
        console.log(TAG + line);

        for (let i = 0; i < PUSH_LINES; i += 1) {
            link.pushed += 1;           // the game leaves out a line that equals the one before
            console.log("KSSKY-PUSH " + link.pushed + " " + PUSH_TEXT);
        }

        link.soonUntil = Date.now() + SOON_FOR_MS;
    };

    const readNow = function () {
        const request = new XMLHttpRequest();
        const asked = link.asked;

        const done = function (text) {
            if (asked !== link.asked) { return; }

            link.waiting = 0;
            link.readAt = Date.now();

            try { link.answer = text ? JSON.parse(text) : null; } catch (ignore) { link.answer = null; }
        };

        request.onload = function () { done(request.responseText); };
        request.onerror = function () { done(""); };
        request.open("GET", FEED, true);
        request.send();
    };

    const inSlot = function (fn) {
        const phase = Date.now() % SLOT_MS;

        if (phase < SLOT_OPEN_MS) { fn(); return; }

        window.setTimeout(function () { inSlot(fn); }, Math.max(1, SLOT_MS - phase));
    };

    const readSometimes = function (now) {
        if (link.waiting && now - link.waiting < READ_TIMEOUT_MS) { return; }

        if (now - link.readAt < (now < link.soonUntil ? READ_SOON_MS : READ_MS)) { return; }

        link.waiting = now;
        link.asked += 1;
        inSlot(readNow);
    };

    const online = function () {
        const session = window.ModelUISessionState;
        const flags = window.InSessionFlags;

        return document.body.classList.contains("multiplayer")
            || Boolean(session && flags && flags.Multiplayer && (session.end_session_flag & flags.Multiplayer) !== 0);
    };

    /** Why the sky can't be changed now: a title and what to do about it. Null when all is well. */
    const problem = function () {
        const answer = link.answer;
        const weather = answer && answer.weather;

        if (online()) { return ["The server runs the sky here", "KS Sky works in single player."]; }

        if (!link.readAt) { return ["Looking for EvoForge...", ""]; }

        if (!answer || !answer.at || Math.abs(Date.now() - answer.at) > SILENT_MS) {
            return ["EvoForge isn't running", "KS Sky needs the free EvoForge app. Open it and leave it open while you drive."];
        }

        if (!weather) { return ["EvoForge doesn't offer the weather", "Update EvoForge, then restart the game."]; }

        if (weather.allowed) { return null; }

        if (weather.scope === "server") { return ["The server runs the sky here", "KS Sky works in single player."]; }

        if (weather.reason === "module") {
            return ["EvoForge's module isn't in the game", "In EvoForge: Settings > Online, allow the in-game DLL. Then restart the game."];
        }

        if (weather.reason === "no_session") { return ["Almost there", "Drive off first, then the sky is yours."]; }

        return ["EvoForge can't change the sky now", "Update EvoForge, then restart the game."];
    };

    const weatherNow = function () { return (link.answer && link.answer.weather) || {}; };

    ACEUIAppLoader.shared.register("kssky.evoforge", {
        problem: problem,
        read: readSometimes,
        weather: weatherNow,
        /** `target` holds only what should change: clouds (0 to 3), rain, fog and wind (0 to 1). */
        setSky: function (target, ms) { send("meteo set " + JSON.stringify({ target: target, ms: ms })); },
        setTime: function (minutes) { send("meteo time " + JSON.stringify({ h: Math.floor(minutes / 60), m: minutes % 60 })); },
        jump: function (seconds) { send("meteo time " + JSON.stringify({ jump: seconds })); },
        release: function (ms) { send("meteo release " + JSON.stringify({ ms: ms })); }
    });
}());
