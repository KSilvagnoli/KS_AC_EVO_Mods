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

    /** What you can carry: the kinds in sets/cargo.zip, their names here and a word about each. */
    const LOADS = [
        ["cardboard", "Cardboard box", "A light box that slides and bumps softly."],
        ["fluid_bottles", "Fluid bottles", "Oil and washer fluid. You hear the liquid move."],
        ["tools", "Tools", "A toolbox that clinks over bumps."],
        ["soft_bag", "Bag", "A soft bag, the quietest thing to carry."],
        ["metal_parts", "Metal parts", "Brake pads and other parts that clank."],
        ["hard_case", "Hard case", "A sturdy case, for example for a camera lens."],
        ["food_boxes", "Food boxes", "Catering boxes. Light, so they slide early."],
        ["wood_crate", "Wooden crate", "A heavy crate that knocks against the side."],
        ["tires", "Tires", "A set of slicks. They thud more than they knock."],
        ["paper", "Papers", "Folders and envelopes that rustle."],
        ["electrical", "Wiring", "Cable reels and fuses."],
        ["battery_blocks", "Batteries", "Heavy blocks that take a hard corner to move."],
        ["fuel_drums", "Fuel drum", "A drum with fuel sloshing inside."],
        ["spray_cans", "Spray cans", "Cans that rattle against each other."],
        ["cups", "Cups", "A tray of coffee cups. Drive gently."],
        ["machine", "Machine", "A compressor or generator, for example."],
        ["folding_chairs", "Folding chairs", "Chairs that clatter over bumps."],
        ["banner_rolls", "Banner rolls", "Long rolls that slide from side to side."],
        ["band_drums", "Drums", "A drum kit. You hear the skins over bumps."]
    ];
    const LOAD_KEY = "load_";
    const ON_KEY = "on_";
    const WINDOW_WIDTH = "38rem";
    /** Each sound: its name for the sound program, its name here, what it is, and its volume to begin with. */
    const CONTROLS = [
        ["signal", "Turn signal", "The lever clicking back after a turn. Try it: signal right, turn right, then straighten the wheel."],
        ["switches", "Lights and wipers", "The switches you press: lights, wipers, high beams and hazards. Each wiper speed is one click."],
        ["shifter", "Shifter", "The gear lever or the paddles. A quick shift from 2nd to 3rd sounds harder than a slow one."],
        ["pedals", "Pedals", "The clutch touching the floor and coming back up. Old cars squeak now and then."],
        ["chimes", "Warning tones", "Low fuel, seat belt and headlights left on. Try it: switch the car off with the lights on."],
        ["brake", "Parking brake", "The lever or switch going on and off. This one needs the KS Parking Brake mod."]
    ];
    const CAR = [
        ["engine", "Engine ticking", "Hot metal ticking as it cools. Try it: drive hard for a few minutes, then switch the engine off.", 85],
        ["fan", "Radiator fan", "Keeps running after a hard drive, in cars that do this. The Golf 8 R does, the MX-5 NA doesn't."],
        ["pump", "Fuel pump", "The click and hum when you switch the ignition on. Wait two seconds before you start the engine."],
        ["popups", "Pop-up headlights", "The motors that raise and lower them, in the six cars that have them. The MX-5 NA and RX-7, for example."],
        ["squeal", "Brake squeal", "A squeal over the last few feet of a stop. Often with cold brakes, rarely with warm ones."],
        ["rattles", "Rattles", "Trim that rattles over bumps and creaks in corners. More in old cars, and far more after a crash."],
        ["reverse", "Reverse gear", "The whine while you back up, higher the faster you go. Some modern cars beep once when you select it."],
        ["kinkon", "65 mph chime", "The two-tone chime old Japanese cars played above 65 mph. Only the AE86 has it, unless you add more cars."]
    ];
    const ABOARD = [
        ["riders", "Passengers", "They get in, buckle up and react. A gasp when you brake late, for example. Only with EifelRP."],
        ["cargo", "Cargo", "Things you carry sliding and knocking. Try it: pick Tools on the Cargo page, then take a corner fast."]
    ];
    const SOUNDS = CONTROLS.concat(CAR, ABOARD);

    const get = function (key) { return ACEUIAppLoader.settings.get(NAME, key); };

    const onPage = function (page) { return function () { return get("page") === page; }; };

    const heading = function (page, name, label) {
        return { key: page + "_" + name, type: "section", label: label, columns: 3, when: onPage(page) };
    };

    const switchFor = function (sound) {
        return { key: ON_KEY + sound[0], type: "toggle", label: sound[1], value: true, hint: sound[2] };
    };

    const volumeFor = function (sound) {
        return {
            key: sound[0], type: "range", label: sound[1], value: sound[3] || 60, min: 0, max: 100, step: 5, unit: "%", digits: 0,
            hint: sound[2]
        };
    };

    ACEUIAppLoader.settings.define(NAME, [
        {
            key: "page", type: "choice", label: "Show", value: "sounds", options: ["sounds", "volume", "load"],
            segmented: true, labels: { sounds: "On and off", volume: "Volume", load: "Cargo" },
            hint: "On and off: which sounds you want. Volume: how loud each one is. Cargo: what you carry."
        },
        heading("sounds", "controls", "Controls")
    ].concat(CONTROLS.map(switchFor), [heading("sounds", "car", "Car")], CAR.map(switchFor), [
        {
            key: "others", type: "toggle", label: "Chime in more cars", value: false,
            hint: "Adds the 65 mph chime to the 240Z, MX-5 NA, RX-7, NSX-R, S2000 and Supra."
        },
        heading("sounds", "aboard", "On board")
    ], ABOARD.map(switchFor), [heading("volume", "controls", "Controls")], CONTROLS.map(volumeFor), [
        {
            key: "take", type: "choice", label: "Brake sound", value: "vary", options: ["vary", "1", "2", "3"],
            segmented: true, labels: { vary: "Vary" },
            hint: "Which of the three parking brake recordings you hear. Vary plays a different one each time."
        },
        heading("volume", "car", "Car")
    ], CAR.map(volumeFor), [heading("volume", "aboard", "On board")], ABOARD.map(volumeFor), [
        { key: "load_place", type: "section", label: "Where it is", when: onPage("load") },
        {
            key: "where", type: "choice", label: "Cargo is in the", value: "seat", options: ["seat", "trunk"],
            segmented: true, labels: { seat: "Seat", trunk: "Trunk" },
            hint: "On the passenger seat or in the trunk. The trunk sounds muffled, and things slide farther there."
        },
        { key: "load_carry", type: "section", label: "What you carry", flow: "chips", when: onPage("load") }
    ], LOADS.map(function (load) {
        return { key: LOAD_KEY + load[0], type: "toggle", label: load[1], value: false, hint: load[2] };
    })), { width: WINDOW_WIDTH, hints: "footer" });

    const report = function (on, tried) {
        const load = LOADS.map(function (one) { return one[0]; }).filter(function (key) { return get(LOAD_KEY + key); });

        const said = { on: on };

        SOUNDS.forEach(function (sound) { said[sound[0]] = get(ON_KEY + sound[0]) ? get(sound[0]) : 0; });
        said.others = get("others");
        said.where = get("where");
        said.take = get("take");
        said.load = load;
        said.tried = tried || "";
        console.log("KSCARSOUNDS " + JSON.stringify(said));

        for (let i = 0; i < PUSH_LINES; i += 1) { console.log(PUSH_LINE); }
    };

    /** The sound to play after that option changed: the one it belongs to. */
    const exampleFor = function (key) {
        if (key === "take") { return "brake"; }

        return key.indexOf(ON_KEY) === 0 ? key.slice(ON_KEY.length) : key;
    };

    const attach = function () {
        const state = { since: Date.now(), timer: 0, stop: null };
        const later = function (tried, wait) {
            window.clearTimeout(state.timer);
            state.timer = window.setTimeout(function () { report(true, tried); }, wait);
        };

        state.stop = ACEUIAppLoader.settings.onChange(NAME, function (key) {
            const settled = Date.now() - state.since > SETTLE_MS;

            if (key === "page") { return; }

            later(settled ? exampleFor(key) : "", REPORT_AFTER_MS);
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
