/*
 * KS Car Sounds -- the settings of the sound mod, in the side menu.
 *
 * The game's UI cannot play sounds or talk to other programs, so the sounds come from a small
 * program beside the game. This page only writes the settings to the game's log, which that
 * program reads. Switching this app off in the side menu mutes the sounds.
 */
(function () {
    const me = ACEUIAppLoader.app("kscarsounds");

    const NAME = "kscarsounds";
    const REPORT_AFTER_MS = 250;
    /** Stored values arrive a moment after the page: those are not the player trying a volume. */
    const SETTLE_MS = 4000;
    /** The game writes its log in blocks of 4 KB, so a short line can wait for minutes. These push it out. */
    const PUSH_LINES = 5;
    const PUSH_LINE = "KSCARSOUNDS-PUSH " + new Array(1001).join(".");

    ACEUIAppLoader.settings.define(NAME, [
        { key: "signal", type: "range", label: "Turn signal volume", value: 60, min: 0, max: 100, step: 5, unit: "%", digits: 0 },
        { key: "brake", type: "range", label: "Parking brake volume", value: 60, min: 0, max: 100, step: 5, unit: "%", digits: 0 },
        {
            key: "take", type: "choice", label: "Parking brake version", value: "vary", options: ["vary", "1", "2", "3"],
            segmented: true, labels: { vary: "Vary" }
        },
        { key: "engine", type: "range", label: "Engine ticking volume", value: 60, min: 0, max: 100, step: 5, unit: "%", digits: 0 },
        { key: "popups", type: "range", label: "Pop-up headlights volume", value: 60, min: 0, max: 100, step: 5, unit: "%", digits: 0 }
    ]);

    const report = function (on, tried) {
        const get = function (key) { return ACEUIAppLoader.settings.get(NAME, key); };

        console.log("KSCARSOUNDS " + JSON.stringify({
            on: on, signal: get("signal"), brake: get("brake"), engine: get("engine"),
            popups: get("popups"), take: get("take"), tried: tried || ""
        }));

        for (let i = 0; i < PUSH_LINES; i += 1) { console.log(PUSH_LINE); }
    };

    const attach = function () {
        const state = { since: Date.now(), timer: 0, stop: null };
        const later = function (tried, wait) {
            window.clearTimeout(state.timer);
            state.timer = window.setTimeout(function () { report(true, tried); }, wait);
        };

        state.stop = ACEUIAppLoader.settings.onChange(NAME, function (key) {
            const settled = Date.now() - state.since > SETTLE_MS;

            later(settled ? (key === "take" ? "brake" : key) : "", REPORT_AFTER_MS);
        });

        later("", SETTLE_MS / 2);

        return state;
    };

    const detach = function (state) {
        window.clearTimeout(state.timer);

        if (typeof state.stop === "function") { state.stop(); }

        report(false, "");
    };

    me.mount(attach, detach);
}());
