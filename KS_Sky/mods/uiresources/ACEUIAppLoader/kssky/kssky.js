/*
 * KS Sky -- the time of day and the weather while you drive, in single player.
 *
 * The sun and the moon travel along a line of dots: drag them and the time follows. Around it are the
 * strength of clouds, rain and fog, the weather, and moods that set everything at once. Each of those
 * folds away. The changes themselves are made by EvoForge, see evoforge.js; draw.js has the looks.
 */
(function () {
    const me = ACEUIAppLoader.app("kssky");

    const NAME = "kssky";
    const EVO = ACEUIAppLoader.shared.get("kssky.evoforge");
    const DRAW = ACEUIAppLoader.shared.get("kssky.draw");

    const DRAW_MS = 100;
    const MINE_MS = 4000;               // what you just chose wins over an older answer for this long
    const SEND_AFTER_MS = 500;          // quick clicks on a slider become one change
    const DAY_MIN = 1440;
    const STEP_MIN = 5;
    const DOTS = 49;
    const ARC_TOP_EM = 0.75;
    const ARC_EM = 4.2;
    const PARTS = 10;                   // of a slider
    const LAPSE_MS = 1000;              // the time-lapse moves the sun at most this often
    const LAPSE_STEP_S = 60;            // and by at least a minute of the day, so a slow day doesn't fill the log
    const LAPSE_DAYS = 2;               // then it stops by itself
    const SOAK_MS = 60000;              // rain before "After the rain", so the road is really wet
    const NEAR_PX = 60;                 // the mouse this close wakes the window up
    const OWN_KEPT = 9;
    const NAME_LENGTH = 16;

    /** What EvoForge can set: the game's own scales. Clouds go to 3, the others to 1. */
    const SLIDERS = [["clouds", "Clouds", 3, "#dfe8f2"], ["rain", "Rain", 1, "#58b4ff"], ["fog", "Fog", 1, "#c9d3da"]];

    const sky = function (clouds, rain, fog, wind) { return { clouds: clouds, rain: rain, fog: fog, wind: wind }; };

    const WEATHER = [
        ["clear", "Clear", sky(0, 0, 0, 0.2), "#ffd166"],
        ["clouds", "Clouds", sky(0.9, 0, 0, 0.2), "#dfe8f2"],
        ["overcast", "Overcast", sky(2.2, 0, 0, 0.3), "#b9c6d3"],
        ["drizzle", "Drizzle", sky(2, 0.2, 0, 0.4), "#8fd0ff"],
        ["rain", "Rain", sky(2.2, 0.5, 0.05, 0.6), "#58b4ff"],
        ["storm", "Storm", sky(2.8, 1, 0.15, 1), "#b79bff"]
    ];
    const SOAK = sky(2.4, 1, 0.1, 0.6);

    /** Name, minute of the day, sky, and whether it has to rain first. */
    const MOODS = [
        ["Sunrise", 400, sky(0.4, 0, 0.08, 0.2)],
        ["Bright day", 780, sky(0.2, 0, 0, 0.2)],
        ["Golden hour", 1190, sky(0.5, 0, 0.03, 0.2)],
        ["Blue hour", 1270, sky(0.5, 0, 0.05, 0.2)],
        ["Starry night", 30, sky(0, 0, 0, 0.1)],
        ["Foggy morning", 435, sky(1, 0, 0.55, 0.1)],
        ["After the rain", 1140, sky(1, 0, 0.1, 0.3), true],
        ["Rainy night", 1350, sky(2.2, 0.5, 0.08, 0.6)]
    ];

    const get = function (key) { return ACEUIAppLoader.settings.get(NAME, key); };
    const clamp = ACEUIAppLoader.clamp;

    /** What you chose here, and when. `later` is the second half of "After the rain". */
    const mine = { sky: null, skyAt: 0, minutes: 0, minutesAt: 0, mood: "", dragging: "", sendTimer: 0, later: null, lapse: 0, lapseFrom: 0 };
    const open = { sliders: true, weather: true, moods: true };
    const own = { moods: [], ready: false };

    // ---- time and sky ------------------------------------------------------------------

    const number = function (value) { return typeof value === "number" && Number.isFinite(value) ? value : null; };

    /** Minutes since midnight. Yours while it's fresh, else the clock the game shows. */
    const minutesNow = function () {
        if (mine.dragging === "time" || (!mine.lapse && Date.now() - mine.minutesAt < MINE_MS)) { return mine.minutes; }

        const car = window.ModelCurrentCar || {};

        return ((Number(car.time_of_day_hours) || 0) * 60 + (Number(car.time_of_day_minutes) || 0)) % DAY_MIN;
    };

    /** The sky as it is, or as you just asked for it. */
    const skyNow = function () {
        const state = EVO.weather().state || {};
        const held = state.active ? state.target || state.to || state.cur : state.cur || state.game;
        const found = {};

        if (mine.sky && (mine.dragging || mine.sendTimer || Date.now() - mine.skyAt < MINE_MS)) { return mine.sky; }

        SLIDERS.forEach(function (slider) {
            const value = held ? number(held[slider[0]]) : null;

            found[slider[0]] = value === null ? (mine.sky ? mine.sky[slider[0]] : 0) : value;
        });

        return found;
    };

    const fadeMs = function () { return Number(get("fade")) * 1000; };

    const stopLapse = function () {
        if (!mine.lapse) { return; }

        mine.lapse = 0;
        me.log("time-lapse stopped");
    };

    const sendSky = function (target, ms) {
        window.clearTimeout(mine.sendTimer);
        mine.sendTimer = 0;
        mine.sky = Object.assign({}, skyNow(), target);
        mine.skyAt = Date.now();
        EVO.setSky(target, ms);
    };

    const chooseSky = function (target) {
        if (EVO.problem()) { return; }

        mine.mood = "";
        mine.later = null;
        sendSky(target, fadeMs());
    };

    const sendTime = function (minutes) {
        mine.minutes = ((Math.round(minutes) % DAY_MIN) + DAY_MIN) % DAY_MIN;
        mine.minutesAt = Date.now();
        EVO.setTime(mine.minutes);
    };

    const allMoods = function () { return MOODS.concat(own.moods); };

    const setMood = function (mood) {
        if (EVO.problem()) { return; }

        stopLapse();
        sendTime(mood[1]);
        mine.mood = mood[0];
        mine.later = mood[3] ? { at: Date.now() + SOAK_MS, target: mood[2] } : null;
        sendSky(mood[3] ? SOAK : mood[2], mood[3] ? 0 : fadeMs());
        me.log("mood " + mood[0]);
    };

    const nextMood = function () {
        const list = allMoods();
        const names = list.map(function (mood) { return mood[0]; });

        setMood(list[(names.indexOf(mine.mood) + 1) % list.length]);
    };

    const giveBack = function () {
        if (EVO.problem()) { return; }

        stopLapse();
        mine.mood = "";
        mine.sky = null;
        mine.later = null;
        EVO.release(fadeMs());
    };

    const toggleLapse = function () {
        if (mine.lapse) { stopLapse(); return; }

        if (EVO.problem()) { return; }

        mine.lapse = Date.now();
        mine.lapseFrom = mine.lapse;
        mine.minutesAt = 0;
        me.log("time-lapse, a day in " + lapseText());
    };

    /** The second half of a mood, and the next step of the time-lapse. */
    const goOn = function (now) {
        if (mine.later && now >= mine.later.at) {
            const target = mine.later.target;

            mine.later = null;

            if (!EVO.problem()) { sendSky(target, fadeMs()); }
        }

        // the game's own clock goes on as well, at its speed of one
        const faster = DAY_MIN / Number(get("lapseMin")) - 1;

        if (!mine.lapse || mine.dragging === "time" || now - mine.lapse < Math.max(LAPSE_MS, LAPSE_STEP_S / faster * 1000)) { return; }

        if (EVO.problem() || now - mine.lapseFrom > LAPSE_DAYS * Number(get("lapseMin")) * 60000) { stopLapse(); return; }

        EVO.jump(Math.round((now - mine.lapse) / 1000 * faster));
        mine.lapse = now;
    };

    // ---- your own moods ------------------------------------------------------------------

    const keepOwn = function () { me.remember("moods", own.moods); };

    const loadOwn = function () {
        const was = me.recall("moods", null);

        if (Array.isArray(was)) {
            own.moods = was.filter(function (mood) { return Array.isArray(mood) && typeof mood[0] === "string" && typeof mood[1] === "number" && mood[2]; });
            own.ready = true;
        }

        return own.ready;
    };

    const addOwn = function (name) {
        const now = skyNow();
        const clean = name.replace(/\s+/g, " ").trim().slice(0, NAME_LENGTH);
        const taken = allMoods().map(function (mood) { return mood[0]; });
        let unique = clean;

        for (let i = 2; taken.indexOf(unique) >= 0; i += 1) { unique = clean + " " + i; }

        own.moods.push([unique, minutesNow(), { clouds: now.clouds, rain: now.rain, fog: now.fog }]);
        own.ready = true;
        mine.mood = unique;
        keepOwn();
        me.log("saved mood " + unique);
    };

    const dropOwn = function (name) {
        own.moods = own.moods.filter(function (mood) { return mood[0] !== name; });
        keepOwn();
    };

    // ---- words ------------------------------------------------------------------------------

    const lapseText = function () {
        const minutes = Number(get("lapseMin"));
        const rest = minutes % 60;

        return minutes < 60 ? minutes + " min" : Math.floor(minutes / 60) + " h" + (rest ? " " + rest + " min" : "");
    };

    const clockText = function (minutes) {
        const hours = Math.floor(minutes / 60);
        const rest = minutes % 60;
        const two = (rest < 10 ? "0" : "") + rest;

        return get("clock") === "24" ? [(hours < 10 ? "0" : "") + hours + ":" + two, ""] : [(hours % 12 || 12) + ":" + two, hours < 12 ? "AM" : "PM"];
    };

    const weatherIndex = function (now) {
        if (now.rain >= 0.75) { return 5; }

        if (now.rain >= 0.35) { return 4; }

        if (now.rain > 0.03) { return 3; }

        return now.clouds >= 1.7 ? 2 : (now.clouds >= 0.3 ? 1 : 0);
    };

    const arriving = function () {
        const state = EVO.weather().state || {};
        const left = number(state.left);
        const share = number(state.prog);

        return Boolean(state.active) && (left === null ? share !== null && share < 1 : left > 500);
    };

    // ---- settings ------------------------------------------------------------------------------

    const onPage = function (page) { return function () { return get("page") === page; }; };
    const size = me.scaleSpec({ label: "Size", value: 1, min: 0.6, max: 2, step: 0.1 });

    size.hint = "How big it is. 1.5 is half again as big, easy to read from farther away.";

    ACEUIAppLoader.settings.define(NAME, [
        {
            key: "page", type: "choice", label: "Settings for", value: "sky", options: ["sky", "look"], segmented: true,
            labels: { sky: "The sky", look: "Looks" },
            hint: "The sky: how it changes, and keys. Looks: size, colors and fading away."
        },
        { key: "sky_main", type: "section", label: "Changes", when: onPage("sky") },
        {
            key: "fade", type: "choice", label: "New weather takes", value: "15", options: ["0", "15", "60", "300"], segmented: true,
            labels: { 0: "No time", 15: "15 s", 60: "1 min", 300: "5 min" },
            hint: "How long a new sky takes to arrive. No time is good for photos, 1 min looks natural on video. The clock always jumps."
        },
        {
            key: "lapseMin", type: "range", label: "Time-lapse: a day in", value: 10, min: 5, max: 240, step: 5, unit: "min", digits: 0,
            hint: "The play button lets the sun move by itself. 60 is a whole day in an hour. 10 shows a sunset in about a minute. It stops by itself after two days."
        },
        {
            key: "clock", type: "choice", label: "Clock", value: "12", options: ["12", "24"], segmented: true,
            labels: { 12: "6:30 PM", 24: "18:30" },
            hint: "How the time is written."
        },
        {
            key: "back", type: "action", label: "Give the sky back to the game", button: "Give back",
            hint: "The weather goes back to the one you started the drive with. The time stays.",
            press: giveBack
        },
        { key: "keys", type: "section", label: "Keys", when: onPage("sky") },
        {
            key: "toggleKey", type: "key", label: "Show or hide", value: "",
            hint: "A key that shows and hides KS Sky. Click, then press a free key, for example K."
        },
        {
            key: "nextKey", type: "key", label: "Next mood", value: "",
            hint: "A key that goes through the moods one by one, yours too. Click, then press a free key."
        },
        {
            key: "lapseKey", type: "key", label: "Time-lapse", value: "",
            hint: "A key that starts and stops the time-lapse, also while KS Sky has faded away."
        },
        { key: "look_main", type: "section", label: "Looks", when: onPage("look") },
        size,
        {
            key: "colors", type: "choice", label: "Colors", value: "real", options: ["real", "amber", "white"], segmented: true,
            labels: { real: "Real", amber: "Amber", white: "White" },
            hint: "Real: each dot has the color of the sky at that hour. Amber or white: one color for everything."
        },
        {
            key: "glow", type: "range", label: "Glow", value: 50, min: 0, max: 100, step: 10, unit: "%", digits: 0,
            hint: "The soft shine around what's lit. 0 is flat and clean."
        },
        {
            key: "unlit", type: "range", label: "Unlit parts", value: 25, min: 0, max: 60, step: 5, unit: "%", digits: 0,
            hint: "How much you see of the parts that are off."
        },
        {
            key: "dark", type: "range", label: "Background", value: 0, min: 0, max: 100, step: 5, unit: "%", digits: 0,
            hint: "A dark plate behind everything. Helps on a bright road. 0 is none."
        },
        { key: "away_main", type: "section", label: "Fade away", when: onPage("look") },
        {
            key: "away", type: "choice", label: "When you leave it alone", value: "5", options: ["0", "3", "5", "15"], segmented: true,
            labels: { 0: "Stay", 3: "3 s", 5: "5 s", 15: "15 s" },
            hint: "How long after the mouse leaves it fades. Move the mouse near it and it's back."
        },
        {
            key: "dim", type: "range", label: "Faded to", value: 25, min: 0, max: 80, step: 5, unit: "%", digits: 0,
            hint: "How much stays visible. 0 makes it disappear, good while you film."
        }
    ], { width: "30rem", hints: "footer" });

    // ---- the mouse ---------------------------------------------------------------------------------

    const onClick = function (state, node, fn) {
        node.setAttribute("data-nodrag", "");
        state.parts.push(ACEUIAppLoader.dom.on(node, "click", function (event) {
            if (ACEUIAppLoader.otherButton(event)) { return; }

            event.stopPropagation();
            fn();
            state.drawn = 0;
        }));
    };

    /** Shows what a button is while the mouse is on it. */
    const onHover = function (state, node, text) {
        state.parts.push(ACEUIAppLoader.dom.on(node, "mouseenter", function () { state.hover = text; state.drawn = 0; }));
        state.parts.push(ACEUIAppLoader.dom.on(node, "mouseleave", function () { if (state.hover === text) { state.hover = null; state.drawn = 0; } }));
    };

    /** Follows the mouse from a press until it's let go. Gives 0 to 1 along the track. */
    const onSlide = function (state, track, moved, dropped) {
        const share = function (event) {
            const box = track.getBoundingClientRect();

            return box.width ? clamp((event.clientX - box.left) / box.width, 0, 1) : 0;
        };

        track.setAttribute("data-nodrag", "");
        state.parts.push(ACEUIAppLoader.dom.on(track, "mousedown", function (event) {
            if (ACEUIAppLoader.otherButton(event) || EVO.problem()) { return; }

            const stops = [];
            const stop = function () {
                stops.forEach(function (off) { off(); });
                state.endSlide = null;
                dropped();
                mine.dragging = "";
                state.drawn = 0;
            };

            event.stopPropagation();
            event.preventDefault();
            moved(share(event));
            state.drawn = 0;
            stops.push(ACEUIAppLoader.dom.on(window, "mousemove", function (next) { moved(share(next)); state.drawn = 0; }));
            stops.push(ACEUIAppLoader.dom.on(window, "mouseup", stop));
            state.endSlide = stop;
        }));
    };

    // ---- building --------------------------------------------------------------------------------------

    const div = DRAW.div;

    const buildSliders = function (state, parent, kit) {
        state.slidersBox = div(parent, "sk-side sk-left");
        state.sliders = SLIDERS.map(function (slider) {
            const key = slider[0];
            const row = div(state.slidersBox, "sk-slider");
            const icon = kit.icon(row, key, slider[3]);
            const bars = div(row, "sk-bars");
            const lamps = [];

            for (let i = 0; i < PARTS; i += 1) {
                const slot = div(bars, "sk-slot");
                const lamp = kit.lamp(slot, "sk-bar", slider[3]);

                lamp.node.style.height = (0.45 + i * 0.055).toFixed(2) + "em";
                lamps.push(lamp);
            }

            onHover(state, row, slider[1]);
            onSlide(state, bars, function (share) {
                mine.sky = Object.assign({}, skyNow());
                mine.sky[key] = (share < 0.04 ? 0 : Math.ceil(share * PARTS) / PARTS) * slider[2];
                mine.skyAt = Date.now();
                mine.dragging = key;
                mine.mood = "";
                mine.later = null;
            }, function () {
                window.clearTimeout(mine.sendTimer);
                mine.sendTimer = window.setTimeout(function () {
                    const target = {};

                    SLIDERS.forEach(function (one) { target[one[0]] = Math.round(mine.sky[one[0]] * 100) / 100; });
                    mine.sendTimer = 0;

                    if (!EVO.problem()) { sendSky(target, fadeMs()); }
                }, SEND_AFTER_MS);
            });

            return { key: key, most: slider[2], icon: icon, lamps: lamps };
        });
    };

    const place = function (node, minutes, left) {
        node.style.left = (left * 100).toFixed(2) + "%";
        node.style.top = (ARC_TOP_EM + (1 - DRAW.height(minutes)) * ARC_EM).toFixed(2) + "em";
    };

    const buildArc = function (state, parent, kit) {
        const arc = div(parent, "sk-arc");

        state.dots = [];

        for (let i = 0; i < DOTS; i += 1) {
            const minutes = i * DAY_MIN / (DOTS - 1);
            const lamp = kit.lamp(arc, "sk-dot", DRAW.dotColor(minutes % DAY_MIN));

            place(lamp.node, minutes % DAY_MIN, i / (DOTS - 1));
            state.dots.push({ minutes: minutes, lamp: lamp });
        }

        state.bodies = [["sk-sun", "#ffe08a"], ["sk-moon", "#dfe8fb"]].map(function (one) {
            const body = div(arc, "sk-body " + one[0]);
            const color = kit.shade(one[1]);

            body.style.backgroundColor = color;
            body.style.boxShadow = "0 0 1em 0.3em " + DRAW.rgba(color, kit.glow());

            return body;
        });
        onSlide(state, arc, function (share) {
            stopLapse();
            mine.dragging = "time";
            mine.minutes = Math.min(DAY_MIN - STEP_MIN, Math.round(share * DAY_MIN / STEP_MIN) * STEP_MIN);
            mine.minutesAt = Date.now();
        }, function () { mine.mood = ""; sendTime(mine.minutes); });
    };

    const button = function (state, parent, kit, icon, text, fn) {
        const node = div(parent, "sk-button");
        const face = kit.icon(node, icon, "#ffac1c");

        onClick(state, node, fn);
        onHover(state, node, text);

        return face;
    };

    const fold = function (state, key) {
        return function () {
            open[key] = !open[key];
            me.remember("open", open);
            state.lay();
        };
    };

    const buildMiddle = function (state, parent, kit) {
        const middle = div(parent, "sk-middle");

        buildArc(state, middle, kit);

        const bar = div(middle, "sk-line");

        state.buttons = {
            sliders: button(state, bar, kit, "sliders", "Sliders on or off", fold(state, "sliders")),
            moods: button(state, bar, kit, "moods", "Moods on or off", fold(state, "moods"))
        };

        const time = div(bar, "sk-time");

        state.time = div(time, "sk-clock", "");
        state.half = div(time, "sk-half", "");

        const lapse = div(bar, "sk-button");

        state.play = kit.icon(lapse, "play", "#ffac1c");
        state.stop = kit.icon(lapse, "stop", "#ffac1c");
        state.stop.node.classList.add("sk-over");
        state.play.light(false);
        state.stop.light(true);
        onClick(state, lapse, toggleLapse);
        onHover(state, lapse, "Time-lapse");
        state.buttons.weather = button(state, bar, kit, "overcast", "Weather on or off", fold(state, "weather"));
        state.said = div(middle, "sk-said", "");
    };

    const buildWeather = function (state, parent, kit) {
        state.weatherBox = div(parent, "sk-side sk-right");
        state.weather = WEATHER.map(function (one) {
            const cell = div(state.weatherBox, "sk-cell");
            const icon = kit.icon(cell, one[0], one[3]);

            onClick(state, cell, function () { chooseSky(one[2]); });
            onHover(state, cell, one[1]);

            return icon;
        });
    };

    const askName = function (state) {
        const words = clockText(minutesNow());
        const suggested = words[0] + (words[1] ? " " + words[1] : "");

        if (state.naming || own.moods.length >= OWN_KEPT) { return; }

        const box = div(state.box, "sk-naming");
        const input = document.createElement("input");
        const offs = [];

        const done = function (save) {
            if (!state.naming) { return; }

            state.naming = null;
            offs.forEach(function (off) { off(); });

            if (save) { addOwn(input.value.trim() || suggested); }

            box.remove();

            if (save) { state.rebuild(); }
        };

        state.naming = done;
        input.type = "text";
        input.maxLength = NAME_LENGTH;
        input.placeholder = suggested;
        input.className = "sk-input";
        div(box, "sk-naming-text", "Name this sky");
        box.appendChild(input);
        box.setAttribute("data-nodrag", "");

        const save = div(box, "sk-word", "Save");
        const cancel = div(box, "sk-word", "Cancel");

        offs.push(ACEUIAppLoader.input.bindFocus(input, NAME));
        offs.push(ACEUIAppLoader.dom.on(input, "keydown", function (event) {
            event.stopPropagation();

            if (ACEUIAppLoader.keys.is(event, "Enter")) { done(true); } else if (ACEUIAppLoader.keys.is(event, "Escape")) { done(false); }
        }));
        offs.push(ACEUIAppLoader.dom.on(save, "click", function () { done(true); }));
        offs.push(ACEUIAppLoader.dom.on(cancel, "click", function () { done(false); }));
        input.focus();
    };

    const buildMoods = function (state, parent, kit) {
        state.moodsBox = div(parent, "sk-moods");
        state.moods = allMoods().map(function (mood, index) {
            const cell = div(state.moodsBox, "sk-mood");
            const ring = div(cell, "sk-ring");
            const picture = div(ring, "sk-picture");
            const name = mood[0];

            picture.style.backgroundImage = DRAW.picture(mood[1], mood[2]);
            div(cell, "sk-name", name);
            onClick(state, cell, function () { setMood(mood); });

            if (index >= MOODS.length) {
                const drop = div(cell, "sk-drop", "x");

                onClick(state, drop, function () { dropOwn(name); state.rebuild(); });
                onHover(state, drop, "Remove " + name);
            }

            return { name: name, ring: ring };
        });

        if (own.moods.length >= OWN_KEPT) { return; }

        const add = div(state.moodsBox, "sk-mood");

        div(add, "sk-ring sk-plus").innerHTML = kit.svg("plus", "#ffffff");
        div(add, "sk-name", "Save this sky");
        onClick(state, add, function () { askName(state); });
    };

    /** Everything inside, from the settings. Again after each change of the looks or the moods. */
    const build = function (state) {
        const kit = DRAW.kit(get);

        if (state.endSlide) { state.endSlide(); }

        if (state.naming) { state.naming(false); }

        state.parts.forEach(function (off) { if (typeof off === "function") { off(); } });
        state.parts = [];
        state.hover = null;
        state.box.innerHTML = "";
        state.color = kit.shade("#ffac1c");

        const row = div(state.box, "sk-row");

        buildSliders(state, row, kit);
        buildMiddle(state, row, kit);
        buildWeather(state, row, kit);
        buildMoods(state, state.box, kit);
        state.back.style.opacity = String(get("dark") / 100);
        state.lay();
        state.drawn = 0;
    };

    const create = function (root) {
        const state = { root: root, off: [], parts: [], drawn: 0, endSlide: null, naming: null, hover: null, wokenAt: Date.now(), shown: "" };

        root.innerHTML = "";
        root.classList.add("ks-sky");
        state.back = div(root, "sk-back");
        state.box = div(root, "sk-box");
        state.trouble = div(root, "sk-trouble");
        state.troubleTitle = div(state.trouble, "sk-trouble-title", "");
        state.troubleText = div(state.trouble, "sk-trouble-text", "");

        /** Folds each part away or back. The middle stays where it is. */
        state.lay = function () {
            state.slidersBox.style.visibility = open.sliders ? "visible" : "hidden";
            state.weatherBox.style.visibility = open.weather ? "visible" : "hidden";
            state.moodsBox.style.display = open.moods ? "flex" : "none";
            state.buttons.sliders.light(open.sliders);
            state.buttons.weather.light(open.weather);
            state.buttons.moods.light(open.moods);
        };
        state.rebuild = function () { build(state); };

        return state;
    };

    // ---- drawing --------------------------------------------------------------------------------------------

    const put = function (node, text) { if (node.textContent !== text) { node.textContent = text; } };

    const drawTrouble = function (state, trouble) {
        const title = trouble ? trouble[0] : "";

        if (title === state.told) { return; }

        state.told = title;
        state.trouble.style.display = trouble ? "flex" : "none";
        state.box.style.display = trouble ? "none" : "flex";
        put(state.troubleTitle, title);
        put(state.troubleText, trouble ? trouble[1] : "");
        me.log(title || "ready");
    };

    const sayLine = function (now, index) {
        if (mine.later) { return "Raining first, so the road gets wet"; }

        if (mine.lapse) { return "Time-lapse, a day in " + lapseText(); }

        return (mine.mood || (now.fog >= 0.3 && index < 2 ? "Fog" : WEATHER[index][1])) + (arriving() ? ", on its way" : "");
    };

    const draw = function (state) {
        const trouble = EVO.problem();

        drawTrouble(state, trouble);

        if (trouble) { return; }

        const now = skyNow();
        const minutes = minutesNow();
        const day = DRAW.isDay(minutes);
        const index = weatherIndex(now);
        const words = clockText(minutes);

        put(state.time, words[0]);
        put(state.half, words[1]);
        put(state.said, state.hover || sayLine(now, index));
        state.dots.forEach(function (dot) { dot.lamp.light(dot.minutes <= minutes); });
        state.bodies.forEach(function (body, at) {
            body.style.opacity = day === (at === 0) ? "1" : "0";
            place(body, minutes, minutes / DAY_MIN);
        });
        state.weather.forEach(function (icon, at) { icon.light(at === index); });
        state.sliders.forEach(function (slider) {
            const lit = Math.round(clamp(now[slider.key] / slider.most, 0, 1) * PARTS);

            slider.icon.light(lit > 0);
            slider.lamps.forEach(function (lamp, at) { lamp.light(at < lit); });
        });
        state.play.node.style.opacity = mine.lapse ? "0" : "1";
        state.stop.node.style.opacity = mine.lapse ? "1" : "0";
        state.moods.forEach(function (mood) {
            mood.ring.style.boxShadow = mood.name === mine.mood ? "0 0 0 0.12em " + state.color + ", 0 0 0.8em " + state.color : "0 0 0 0.06em rgba(255, 255, 255, 0.4)";
        });
    };

    /** Leave it alone and it fades. The mouse near it, or something it has to say, brings it back. */
    const fadeAway = function (state, now) {
        const wait = Number(get("away")) * 1000;
        const busy = !wait || mine.dragging || state.naming || state.told;
        const wanted = busy || now - state.wokenAt < wait ? "1" : String(get("dim") / 100);

        if (wanted === state.shown) { return; }

        state.shown = wanted;
        state.box.style.opacity = wanted;
        state.back.style.opacity = String(get("dark") / 100 * Number(wanted));
    };

    const wake = function (state, event) {
        const now = Date.now();

        if (now - state.wokenAt < DRAW_MS) { return; }

        const box = state.root.getBoundingClientRect();

        if (event.clientX > box.left - NEAR_PX && event.clientX < box.right + NEAR_PX && event.clientY > box.top - NEAR_PX && event.clientY < box.bottom + NEAR_PX) {
            state.wokenAt = now;
        }
    };

    const tick = function (state) {
        const now = Date.now();

        EVO.read(now);
        goOn(now);

        if (now - state.drawn < DRAW_MS || ACEUIAppLoader.hudHidden()) { return; }

        state.drawn = now;
        draw(state);
        fadeAway(state, now);
    };

    // ---- lifecycle ---------------------------------------------------------------------------------------------

    /** After a restart of the game its storage arrives a moment later than this page. */
    const restore = function (state) {
        const was = me.recall("open", null);

        if (was) { Object.keys(open).forEach(function (key) { open[key] = was[key] !== false; }); }

        if (loadOwn() || was) { state.rebuild(); }

        return own.ready;
    };

    const attach = function (root) {
        const state = create(root);

        build(state);

        if (!restore(state)) { ACEUIAppLoader.persist.whenHudReady(function () { if (!own.ready) { restore(state); } }); }

        state.ui = me.panel(root, function () { tick(state); });
        state.scale = me.scale(root, { min: 0.6, max: 2, step: 0.1 });
        state.off = [
            ACEUIAppLoader.settings.onChange(NAME, function (key) { if (key !== "page") { state.shown = ""; state.wokenAt = Date.now(); build(state); } }),
            ACEUIAppLoader.keys.bind(function () { return get("nextKey"); }, nextMood),
            ACEUIAppLoader.keys.bind(function () { return get("lapseKey"); }, toggleLapse),
            ACEUIAppLoader.dom.on(window, "mousemove", function (event) { wake(state, event); })
        ];

        return state;
    };

    const detach = function (state) {
        if (state.endSlide) { state.endSlide(); }

        if (state.naming) { state.naming(false); }

        window.clearTimeout(mine.sendTimer);
        mine.sendTimer = 0;
        mine.later = null;
        stopLapse();
        state.parts.concat(state.off).forEach(function (off) { if (typeof off === "function") { off(); } });
        state.scale.stop();
        state.ui.stop();
    };

    me.mount(attach, detach);
    me.toggle(function () { return get("toggleKey"); });
}());
