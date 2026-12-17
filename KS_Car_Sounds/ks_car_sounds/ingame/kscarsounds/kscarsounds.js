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

    /** What you can carry: the kinds in sets/cargo.zip and their names here. */
    const LOADS = [
        ["cardboard", "Cardboard box"], ["fluid_bottles", "Fluid bottles"], ["tools", "Tools"],
        ["soft_bag", "Bag"], ["metal_parts", "Metal parts"], ["hard_case", "Hard case"],
        ["food_boxes", "Food boxes"], ["wood_crate", "Wooden crate"], ["tires", "Tires"],
        ["paper", "Papers"], ["electrical", "Wiring"], ["battery_blocks", "Batteries"],
        ["fuel_drums", "Fuel drum"], ["spray_cans", "Spray cans"], ["cups", "Cups"],
        ["machine", "Machine"], ["folding_chairs", "Folding chairs"], ["banner_rolls", "Banner rolls"],
        ["band_drums", "Drums"]
    ];
    const LOAD_KEY = "load_";
    const WINDOW_WIDTH = "26rem";

    ACEUIAppLoader.settings.define(NAME, [
        { key: "volumes", type: "section", label: "Volume", columns: 2 },
        { key: "signal", type: "range", label: "Turn signal", value: 60, min: 0, max: 100, step: 5, unit: "%", digits: 0 },
        { key: "brake", type: "range", label: "Parking brake", value: 60, min: 0, max: 100, step: 5, unit: "%", digits: 0 },
        { key: "engine", type: "range", label: "Engine ticking", value: 85, min: 0, max: 100, step: 5, unit: "%", digits: 0 },
        { key: "popups", type: "range", label: "Pop-up headlights", value: 60, min: 0, max: 100, step: 5, unit: "%", digits: 0 },
        { key: "shifter", type: "range", label: "Shifter", value: 60, min: 0, max: 100, step: 5, unit: "%", digits: 0 },
        { key: "cargo", type: "range", label: "Cargo", value: 60, min: 0, max: 100, step: 5, unit: "%", digits: 0 },
        { key: "more", type: "section", label: "Parking brake" },
        {
            key: "take", type: "choice", label: "Version", value: "vary", options: ["vary", "1", "2", "3"],
            segmented: true, labels: { vary: "Vary" }
        },
        { key: "place", type: "section", label: "Cargo" },
        {
            key: "where", type: "choice", label: "Where", value: "seat", options: ["seat", "trunk"],
            segmented: true, labels: { seat: "Seat", trunk: "Trunk" }
        },
        { key: "carry", type: "section", label: "On board", flow: "chips" }
    ].concat(LOADS.map(function (load) {
        return { key: LOAD_KEY + load[0], type: "toggle", label: load[1], value: false };
    })), { width: WINDOW_WIDTH });

    const report = function (on, tried) {
        const get = function (key) { return ACEUIAppLoader.settings.get(NAME, key); };
        const load = LOADS.map(function (one) { return one[0]; }).filter(function (key) { return get(LOAD_KEY + key); });

        console.log("KSCARSOUNDS " + JSON.stringify({
            on: on, signal: get("signal"), brake: get("brake"), engine: get("engine"),
            popups: get("popups"), shifter: get("shifter"), cargo: get("cargo"),
            where: get("where"), take: get("take"), load: load, tried: tried || ""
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
