/*
 * KS HUD -- a windshield head-up display: what you need while driving, in one small piece above the wheel,
 * so you never have to look elsewhere. It can stand in for the game's own speedometer and tire widget.
 *
 * Two styles: Clean, the digits and thin lines of a real car's HUD, and Gauges, thin analog dials for car fans.
 * Most of it stays quiet until it matters: the aids show while they work, the tires take a color only when
 * they're cold or hot, fuel and temperature show when they need you.
 *
 * It only reads what the game's UI already knows about your car, twenty times a second. Display only.
 */
(function () {
    const me = ACEUIAppLoader.app("kshud");
    const icons = ACEUIAppLoader.shared.get("kshud.icons");
    const percar = ACEUIAppLoader.shared.get("kshud.percar");

    const NAME = "kshud";
    const SAMPLE_MS = 50;
    const MAP_MS = 250;
    const REPORT_MS = 60000;
    const SHOW_ALL_MS = 8000;

    const FLICKER_MS = 220;         // ABS and TC at work, as in Dash Lights
    const ACTING_FOR_MS = 900;      // a short moment of ABS is still worth seeing
    const CHANGED_FOR_MS = 3000;    // a level you just changed shows itself
    const SHIFT_MS = 140;           // the shift light, fast

    const HUD_COLORS = { white: "#f4f4f4", green: "#46f08c", cyan: "#5fd8ff", amber: "#ffb43c" };
    const WARN = { amber: "#ffac1c", red: "#ff4034", blue: "#4a95ff", needle: "#ff9a1f" };

    const MPH_PER_MS = 2.236936;
    const KMH_PER_MS = 3.6;
    const MI_PER_KM = 0.621371;
    const GAL_PER_L = 0.264172;
    const G = 9.80665;

    const HOT_C = 100;              // the same limits as KS Dash Lights and the game's speedometer
    const COLD_C = 60;
    const LOW_FUEL = 0.15;
    const LAST_FUEL = 0.05;
    const COLD_TIRE = 0.75;         // the game's tire widget: 1 is just right, 0 cold, 2 too hot
    const HOT_TIRE = 1.3;
    const FLAT = 0.75;
    const ZOOM_NOTCH = 1.12;        // one notch of the mouse wheel on the map
    const DOUBLE_CLICK_MS = 400;

    const get = function (key) { return ACEUIAppLoader.settings.get(NAME, key); };

    // ---- what the car says ---------------------------------------------------------

    const number = function (value) { return typeof value === "number" && isFinite(value) ? value : 0; };

    const AIDS = [
        { key: "tc", level: "tc_level", acting: "tc_active", icon: "stability", label: "TC" },
        { key: "abs", level: "abs_level", acting: "abs_active", icon: "abs", label: "" },
        { key: "esc", level: "esc_level", acting: "esc_active", icon: "stability", label: "ESC" }
    ];

    const read = function (car) {
        const low = car.low_frequency || {};
        const aids = low.electronics || {};
        const most = low.electronics_max_limit || {};
        const kind = low.engine_type;
        const g = car.g_forces || {};

        return {
            electric: kind === 1 || /elec/i.test(String(kind)),
            running: car.is_engine_running !== false,
            ignition: car.is_ignition_on !== false,
            ms: Math.abs(number(car.display_speed_ms)),
            rpm: number(car.rpm),
            revs: Math.max(0, Math.min(1.05, number(car.rpm_percent))),
            gear: String(car.gear === undefined || car.gear === null ? "" : car.gear),
            shift: Boolean(car.is_change_up_rpm),
            limiter: Boolean(car.is_rpm_limiter_on),
            aids: AIDS.map(function (aid) {
                return {
                    has: number(most[aid.level]) > 0 || number(aids[aid.level]) > 0,
                    level: number(aids[aid.level]),
                    acting: car[aid.acting] === true
                };
            }),
            tires: [car.tyre_lf, car.tyre_rf, car.tyre_lr, car.tyre_rr].map(function (tire) {
                const it = tire || {};

                return {
                    known: typeof it.tyre_normalized_temperature_core === "number",
                    heat: number(it.tyre_normalized_temperature_core) || number(it.tyre_normalized_temperature_center),
                    pressure: typeof it.tyre_normalized_pressure === "number" ? it.tyre_normalized_pressure : 1
                };
            }),
            liters: number(car.fuel_liter_current_quantity),
            share: number(car.fuel_liter_current_quantity_percent),
            kmPerLiter: number(car.km_per_fuel_liter),
            charge: number(car.kers_charge_perc),
            water: number(car.water_temperature_c),
            waterKnown: typeof car.water_temperature_c === "number",
            g: { x: number(g.x), y: number(g.y), z: number(g.z) },
            gas: Math.max(0, Math.min(1, number(car.gas_percent))),
            brake: Math.max(0, Math.min(1, number(car.brake_percent)))
        };
    };

    /** True once a number passed `on`, until it is back past `off`: no flickering at the limit. */
    const latched = function (memory, key, value, on, off) {
        const rising = on > off;

        if (rising ? value >= on : value <= on) { memory[key] = true; }

        if (rising ? value < off : value > off) { memory[key] = false; }

        return Boolean(memory[key]);
    };

    /** What a moment of driving looks like, for "Show everything": every piece on, every color used. */
    const pretend = function (at) {
        const t = at / 1000;
        const wave = function (speed, from) { return (Math.sin(t * speed + (from || 0)) + 1) / 2; };
        const revs = 0.25 + 0.75 * wave(1.6);

        return {
            electric: false, running: true, ignition: true, ms: 8 + 30 * wave(0.4), rpm: revs * 7500, revs: revs,
            gear: String(1 + Math.floor(wave(0.4) * 5)), shift: revs > 0.92, limiter: false,
            aids: AIDS.map(function (aid, index) {
                return { has: true, level: index === 2 ? 0 : 1 + index * 2, acting: Math.floor(t / 1.3) % 3 === index };
            }),
            tires: [0.45, 1.0, 1.45, 1.75].map(function (heat, index) {
                return { known: true, heat: heat + 0.1 * Math.sin(t + index), pressure: 1 };
            }),
            liters: 3.4, share: 0.09, kmPerLiter: 12, charge: 0, water: 104, waterKnown: true,
            g: { x: Math.sin(t * 1.3) * 0.9, y: 1, z: Math.cos(t * 0.9) * 0.6 },
            gas: wave(2.1), brake: wave(2.1, Math.PI) > 0.7 ? wave(2.1, Math.PI) : 0
        };
    };

    // ---- settings ------------------------------------------------------------------

    const onPage = function (page) { return function () { return get("page") === page; }; };
    const WHEN = ["needed", "always", "off"];
    const WHEN_LABELS = { needed: "When it matters", always: "Always", off: "Off" };
    const when = function (key, label, value, hint) {
        return { key: key, type: "choice", label: label, value: value, options: WHEN, segmented: true, labels: WHEN_LABELS, hint: hint };
    };

    /** The pieces in the order the player can drag them into. In Gauges the gear sits in the tachometer. */
    const ORDER = [
        { key: "aids", label: "TC, ABS, ESC" }, { key: "revs", label: "Tachometer (Gauges, Retro)" }, { key: "speed", label: "Speed" },
        { key: "gear", label: "Gear" }, { key: "pedals", label: "Pedals" }, { key: "tires", label: "Tires" },
        { key: "fuel", label: "Fuel" }, { key: "temp", label: "Engine temp" }, { key: "g", label: "G-forces" }
    ];

    const size = me.scaleSpec({ label: "Size", value: 1, min: 0.5, max: 3, step: 0.1 });

    size.hint = "How big the HUD is. 1 suits a 1440p screen, try 1.3 for 4K.";

    const wanted = { showAll: null, forget: null };      // set by attach

    /**
     * What each car keeps for itself: where the HUD is and every setting, but the keys, the units and the switch
     * for this itself, which are about you rather than the car.
     */
    const SHARED_KEYS = ["page", "toggleKey", "speedo_key", "tyres_key", "units", "per_car"];
    const perCarKeys = function () {
        return (ACEUIAppLoader.settings.specs(NAME) || []).filter(function (spec) {
            return ["toggle", "range", "choice", "order"].indexOf(spec.type) >= 0 && SHARED_KEYS.indexOf(spec.key) < 0;
        }).map(function (spec) { return spec.key; });
    };

    ACEUIAppLoader.settings.define(NAME, [
        {
            key: "page", type: "choice", label: "Show", value: "show", options: ["show", "look", "game"], segmented: true,
            labels: { show: "What shows", look: "Look", game: "Game HUD" },
            hint: "What shows: each piece on or off. Look: style, size and colors. Game HUD: hide the game's own gauges."
        },
        {
            key: "test", type: "action", label: "Try it out", button: "Show everything",
            hint: "Shows every piece for a few seconds, even the quiet ones, so you can place and size the HUD.",
            press: function () { if (wanted.showAll) { wanted.showAll(); } }
        },
        { key: "show_always", type: "section", label: "Always there", flow: "chips", when: onPage("show") },
        { key: "speed", type: "toggle", label: "Speed", value: true, hint: "Your speed, big, in the middle." },
        { key: "gear", type: "toggle", label: "Gear", value: true, hint: "The gear you're in." },
        { key: "revs", type: "toggle", label: "RPM", value: true, hint: "Clean: a thin arc around the speed. Gauges: a tachometer." },
        { key: "shift", type: "toggle", label: "Shift light", value: true, hint: "The RPM flashes when it's time for the next gear, and on the limiter." },
        { key: "show_quiet", type: "section", label: "Only when it matters", when: onPage("show") },
        when("aids", "TC, ABS, ESC", "needed", "When it matters: a light while they work, and the level for a moment when you change it."),
        when("tires", "Tire temps", "needed", "When it matters: a tire takes a color only when it's cold (blue) or too hot (red). A flat blinks."),
        when("fuel", "Fuel", "needed", "When it matters: shows under 15% with what's left and how far it goes."),
        when("temp", "Engine temp", "needed", "When it matters: blue while the engine is still cold, red when it's too hot."),
        { key: "show_extra", type: "section", label: "Extras", flow: "chips", when: onPage("show") },
        { key: "g", type: "toggle", label: "G-forces", value: false, hint: "A dot in a circle: how hard you brake, accelerate and turn." },
        { key: "pedals", type: "toggle", label: "Pedals", value: false, hint: "Two thin bars: throttle and brake." },
        { key: "map", type: "toggle", label: "Map", value: true, hint: "The game's own mini map, moved beside the HUD. Free roam only: there is no mini map in races." },

        { key: "look_style", type: "section", label: "Style", when: onPage("look") },
        {
            key: "style", type: "choice", label: "Style", value: "clean", options: ["clean", "gauges", "retro"], segmented: true,
            labels: { clean: "Clean", gauges: "Gauges", retro: "Retro" },
            hint: "Clean: big digits and thin lines, like a real car's HUD. Gauges: thin analog dials. Retro: the glowing digital dash of the 80s, best in green or cyan."
        },
        size,
        {
            key: "fit", type: "toggle", label: "Only what this car has", value: true,
            hint: "Leaves out what the car can't do. For example, no TC or ABS in an AE86."
        },
        {
            key: "units", type: "choice", label: "Units", value: "us", options: ["us", "metric"], segmented: true,
            labels: { us: "mph, gal, F", metric: "km/h, L, C" }, hint: "The units for speed, fuel and temperature."
        },
        { key: "look_layout", type: "section", label: "Layout", when: onPage("look"), collapsed: true },
        {
            key: "layout", type: "choice", label: "Layout", value: "row", options: ["row", "arch", "stack"], segmented: true,
            labels: { row: "Wide", arch: "Arch", stack: "Compact" },
            hint: "Wide: everything in one line. Arch: the line bends like the top of a gauge. Compact: the speed on top, the rest below it."
        },
        {
            key: "bend", type: "range", label: "Arch bend", value: 50, min: -100, max: 100, step: 10, unit: "%", digits: 0,
            when: function () { return get("page") === "look" && get("layout") === "arch"; },
            hint: "How much the arch bends. Below 0 it bends the other way, like a smile around the top of the wheel."
        },
        {
            key: "lean", type: "toggle", label: "Lean with the arch", value: true,
            when: function () { return get("page") === "look" && get("layout") === "arch"; },
            hint: "Each piece tilts to follow the arch. Off: they all stay upright."
        },
        {
            key: "order", type: "order", label: "Order, left to right", value: ORDER.map(function (item) { return item.key; }), items: ORDER,
            when: function () { return get("page") === "look" && get("layout") !== "stack"; },
            hint: "Drag the pieces into the order you want, for Wide and Arch. Fuel next to engine temp stack on top of each other."
        },
        { key: "look_light", type: "section", label: "Light", when: onPage("look"), collapsed: true },
        {
            key: "color", type: "choice", label: "Color", value: "white", options: ["white", "green", "cyan", "amber"], segmented: true,
            labels: { white: "White", green: "Green", cyan: "Cyan", amber: "Amber" }, hint: "The color of the digits and lines."
        },
        {
            key: "warn", type: "toggle", label: "Warnings in color", value: true,
            hint: "Amber, red and blue for the aids, the tires and the warnings, and amber needles. Off: everything in one color."
        },
        {
            key: "bright", type: "range", label: "Ignition on", value: 90, min: 20, max: 100, step: 5, unit: "%", digits: 0,
            hint: "How bright the HUD is with the ignition on. Try 60 at night."
        },
        {
            key: "bright_off", type: "range", label: "Ignition off", value: 15, min: 0, max: 100, step: 5, unit: "%", digits: 0,
            hint: "How much you see of the HUD with the ignition off. 0 hides it until you switch the ignition on."
        },
        {
            key: "wake", type: "toggle", label: "Sweep at the start", value: true,
            hint: "The RPM runs up and back down once when you switch the ignition on, as in many real cars."
        },
        {
            key: "glow", type: "range", label: "Glow", value: 40, min: 0, max: 100, step: 10, unit: "%", digits: 0,
            hint: "The soft shine around digits and icons. 0 is flat and clean."
        },
        {
            key: "unlit", type: "range", label: "Faint parts", value: 15, min: 0, max: 50, step: 5, unit: "%", digits: 0,
            hint: "How much you see of what's off: the RPM track, the outline of the tires, the dial marks."
        },
        {
            key: "dark", type: "range", label: "Background", value: 0, min: 0, max: 100, step: 5, unit: "%", digits: 0,
            hint: "A dark glass behind the HUD, like a dash-top HUD. Helps on a bright road. 0 is none."
        },
        { key: "look_map", type: "section", label: "Map", when: onPage("look"), collapsed: true },
        {
            key: "map_side", type: "choice", label: "Map goes", value: "left", options: ["left", "right", "below"], segmented: true,
            labels: { left: "Left", right: "Right", below: "Below" }, hint: "Where the map sits next to the HUD."
        },
        {
            key: "map_size", type: "range", label: "Map size", value: 100, min: 50, max: 250, step: 10, unit: "%", digits: 0,
            hint: "100% is as tall as the speed."
        },
        {
            key: "map_shape", type: "choice", label: "Shape", value: "soft", options: ["soft", "round", "square"], segmented: true,
            labels: { soft: "Soft", round: "Round", square: "Square" },
            hint: "Soft: round with a faded edge, as the game draws it. Round: a crisp circle. Square: a screen with rounded corners."
        },
        {
            key: "map_zoom", type: "range", label: "Zoom", value: 100, min: 40, max: 300, step: 5, unit: "%", digits: 0,
            hint: "How close the map is. The mouse wheel over the map changes it too, and it stays where you leave it."
        },
        { key: "map_speedzoom", type: "toggle", label: "Zoom out at speed", value: true, hint: "Shows more of the road ahead the faster you go, as the game's map does." },
        { key: "map_dblclick", type: "toggle", label: "Double-click opens the world map", value: true, hint: "Double-click the map to open the game's big world map." },
        {
            key: "map_bright", type: "range", label: "Map brightness", value: 80, min: 20, max: 100, step: 5, unit: "%", digits: 0,
            hint: "How much the map stands out."
        },

        { key: "look_g", type: "section", label: "G-forces", when: onPage("look"), collapsed: true },
        {
            key: "g_range", type: "range", label: "Edge of the circle", value: 1, min: 0.3, max: 2.5, step: 0.1, unit: "g", digits: 1,
            hint: "How many g put the dot on the edge. A road car corners at about 0.8 g, a race car well over 1.5."
        },
        { key: "look_car", type: "section", label: "Each car", when: onPage("look"), collapsed: true },
        {
            key: "per_car", type: "toggle", label: "Each car its own", value: true,
            hint: "Each car keeps where you put the HUD, what shows and its look. A car you haven't changed yet takes the last car's."
        },
        {
            key: "forget", type: "action", label: "This car", button: "Use the shared layout",
            when: function () { return get("page") === "look" && get("per_car") !== false; },
            hint: "Forgets this car's own layout. It keeps what you see now until you change something, like a new car.",
            press: function () { if (wanted.forget) { wanted.forget(); } }
        },
        { key: "game_hud", type: "section", label: "The game's own HUD", when: onPage("game") },
        {
            key: "hide_speedo", type: "toggle", label: "Hide the game's speedometer", value: true,
            hint: "The round speedometer with gear, RPM and fuel. It's back when you switch KS HUD off."
        },
        {
            key: "hide_tyres", type: "toggle", label: "Hide the game's tire widget", value: true,
            hint: "The tire temperatures and pressures. It's back when you switch KS HUD off."
        },
        {
            key: "speedo_key", type: "key", label: "Speedometer key", value: "",
            hint: "A key that hides the game's speedometer or brings it back. Click, then press a free key. Delete removes it."
        },
        {
            key: "tyres_key", type: "key", label: "Tire widget key", value: "",
            hint: "A key that hides the game's tire widget or brings it back. Click, then press a free key. Delete removes it."
        },
        { key: "game_mine", type: "section", label: "KS HUD", when: onPage("game") },
        {
            key: "toggleKey", type: "key", label: "Show or hide KS HUD", value: "",
            hint: "A key that shows and hides the HUD. Click, then press a free key, for example F7."
        }
    ], { width: "32rem", hints: "footer" });

    // ---- drawing -------------------------------------------------------------------

    const div = function (parent, name) {
        const node = ACEUIAppLoader.dom.div({});

        node.className = name;
        parent.appendChild(node);

        return node;
    };

    /** Writes a style or text only when it changed: the game's UI pays for every write. */
    const put = function (node, what, value) {
        const memo = "_kh_" + what;

        if (node[memo] === value) { return; }

        node[memo] = value;

        if (what === "text") { node.textContent = value; } else { node.style[what] = value; }
    };

    const quiet = function (node, hidden) {
        if (node._kh_quiet === hidden) { return; }

        node._kh_quiet = hidden;
        ACEUIAppLoader.dom.setClass(node, "kh-quiet", hidden);
    };

    const rgb = function (hex) {
        return [1, 3, 5].map(function (at) { return parseInt(hex.slice(at, at + 2), 16); }).join(", ");
    };

    /** A point on a circle; 0 degrees is up, the angle runs clockwise. */
    const point = function (cx, cy, r, degrees) {
        const a = degrees * Math.PI / 180;

        return [(cx + r * Math.sin(a)).toFixed(2), (cy - r * Math.cos(a)).toFixed(2)];
    };

    const arc = function (cx, cy, r, from, to) {
        const a = point(cx, cy, r, from);
        const b = point(cx, cy, r, to);

        return "M" + a[0] + " " + a[1] + " A" + r + " " + r + " 0 " + (to - from > 180 ? 1 : 0) + " 1 " + b[0] + " " + b[1];
    };

    const svg = function (box, paths) {
        return "<svg viewBox=\"0 0 " + box + " " + box + "\">" + paths + "</svg>";
    };

    const stroke = function (d, color, width) {
        return "<path d=\"" + d + "\" fill=\"none\" stroke=\"" + color + "\" stroke-width=\"" + width + "\" stroke-linecap=\"round\"/>";
    };

    const text = function (x, y, value, color, sizeOf) {
        return "<text x=\"" + x + "\" y=\"" + y + "\" fill=\"" + color + "\" font-size=\"" + sizeOf + "\" text-anchor=\"middle\" dominant-baseline=\"middle\">"
            + value + "</text>";
    };

    /** An icon that is faint when off and lit when on, the way Dash Lights draws its lights. */
    const lamp = function (parent, name, colors, look) {
        const node = div(parent, "kh-lamp");
        const unlit = div(node, "kh-unlit");

        unlit.innerHTML = icons.svg(name, "#ffffff");
        unlit.style.opacity = String(look.unlit);

        return {
            node: node, shown: "",
            faces: colors.map(function (color) {
                const glow = div(node, "kh-glow");
                const lit = div(node, "kh-lit");

                glow.style.backgroundImage = "radial-gradient(circle, rgba(" + rgb(color) + ", " + (look.glow / 2).toFixed(2)
                    + ") 0%, rgba(" + rgb(color) + ", 0) 68%)";
                lit.innerHTML = icons.svg(name, color, true);

                return [glow, lit];
            })
        };
    };

    /** -1 off, or which of its colors the lamp shows. */
    const light = function (it, face) {
        const key = String(face);

        if (it.shown === key) { return; }

        it.shown = key;
        it.faces.forEach(function (parts, index) {
            parts.forEach(function (part) { ACEUIAppLoader.dom.setClass(part, "kh-on", index === face); });
        });
    };

    const flicker = function (at, every) { return at % every < every / 2; };

    /** The color for a tire's heat: blue cold, the HUD color just right, amber warm, red too hot. */
    const tireColor = function (heat, look) {
        if (!look.warn) { return look.hud; }

        if (heat < 0.55) { return WARN.blue; }

        if (heat < COLD_TIRE) { return "#7fc4ff"; }

        if (heat <= HOT_TIRE) { return "#2fd673"; }

        return heat < 1.6 ? WARN.amber : WARN.red;
    };

    // ---- the pieces ----------------------------------------------------------------
    //
    // Each piece is { w, h, node, update(now, at, state) } in em. The layout puts them side by side.

    const RING = { from: -125, to: 125, steps: 28, red: 4 };

    /** Clean: the speed in the middle of a thin RPM arc made of short dashes. */
    const cleanSpeed = function (box, look, wants) {
        const withArc = wants.revs;
        const w = withArc ? 6.6 : 5.4;
        const h = withArc ? 6.6 : 3.6;
        const node = div(box, "kh-piece kh-speedo");
        const dashes = [];
        const step = (RING.to - RING.from) / RING.steps;
        const dash = function (index) { return arc(33, 33, 30, RING.from + index * step + 1.5, RING.from + (index + 1) * step - 1.5); };
        let shiftLayer = null;

        if (withArc) {
            const all = [];

            for (let i = 0; i < RING.steps; i += 1) { all.push(dash(i)); }

            const track = div(node, "kh-layer");

            track.innerHTML = svg(66, all.map(function (d) { return stroke(d, look.hud, 2.6); }).join(""));
            track.style.opacity = String(look.unlit);

            for (let i = 0; i < RING.steps; i += 1) {
                const one = div(node, "kh-layer kh-dash");
                const red = i >= RING.steps - RING.red && look.warn;

                one.innerHTML = svg(66, stroke(dash(i), red ? WARN.red : look.hud, 2.6));
                dashes.push(one);
            }

            shiftLayer = div(node, "kh-layer kh-dash");
            shiftLayer.innerHTML = svg(66, all.map(function (d) { return stroke(d, look.warn ? WARN.red : look.hud, 3.4); }).join(""));
        }

        const digits = div(node, "kh-digits kh-text");
        const unit = div(node, "kh-unit kh-text");

        // tops are in each text's own em: the digits are 2.9 times bigger, the unit 0.7
        digits.style.top = withArc ? "0.53em" : "0.03em";
        unit.style.top = withArc ? "6.2em" : "3.93em";
        unit.textContent = look.us ? "MPH" : "KM/H";

        return {
            w: w, h: h, node: node, lit: -1, flash: null,
            update: function (now, at) {
                put(digits, "text", wants.speed ? String(Math.round(now.ms * (look.us ? MPH_PER_MS : KMH_PER_MS))) : "");
                put(unit, "text", wants.speed ? (look.us ? "MPH" : "KM/H") : "");

                if (!withArc) { return; }

                const lit = Math.round(Math.min(1, now.revs) * RING.steps);
                const flashing = wants.shift && (now.shift || now.limiter) && now.running;
                const flash = flashing && flicker(at, SHIFT_MS);

                if (lit !== this.lit) {
                    this.lit = lit;
                    dashes.forEach(function (one, index) { ACEUIAppLoader.dom.setClass(one, "kh-on", index < lit); });
                }

                if (flash !== this.flash) {
                    this.flash = flash;
                    ACEUIAppLoader.dom.setClass(shiftLayer, "kh-on", flash);
                }
            }
        };
    };

    const GEAR_NAMES = { "0": "N", "-1": "R", "": "N" };

    const gearOf = function (now) {
        const name = GEAR_NAMES[now.gear] || now.gear.toUpperCase();

        return name.length > 2 ? name.slice(0, 2) : name;
    };

    const cleanGear = function (box) {
        const node = div(box, "kh-piece kh-gearbox");
        const letter = div(node, "kh-gear kh-text");

        return {
            w: 2.6, h: 3.4, node: node,
            update: function (now) { put(letter, "text", gearOf(now)); }
        };
    };

    /** A dial with marks, numbers, a needle and an inner text: the Gauges style. */
    const dial = function (parent, look, spec) {
        const node = div(parent, "kh-piece kh-dial");
        const marks = div(node, "kh-layer");
        const r = 30;
        const parts = [];
        const sweep = spec.to - spec.from;
        const count = spec.marks;

        for (let i = 0; i <= count; i += 1) {
            const a = spec.from + sweep * i / count;
            const major = i % spec.every === 0;
            const out = point(33, 33, r, a);
            const inn = point(33, 33, r - (major ? 4.5 : 2.4), a);
            const red = spec.redFrom !== undefined && i / count >= spec.redFrom;

            parts.push(stroke("M" + out[0] + " " + out[1] + " L" + inn[0] + " " + inn[1], red && look.warn ? WARN.red : look.hud, major ? 1.5 : 0.9));

            if (major && spec.label) {
                const at = point(33, 33, r - 10, a);

                parts.push(text(at[0], at[1], spec.label(i / count), red && look.warn ? WARN.red : look.hud, spec.font || 6));
            }
        }

        parts.push(stroke(arc(33, 33, r, spec.from, spec.to), look.hud, 0.9));
        marks.innerHTML = svg(66, parts.join(""));
        marks.style.opacity = String(Math.min(1, 0.45 + look.unlit * 2));

        const needle = div(node, "kh-needle");
        const hub = div(node, "kh-hub");

        needle.style.backgroundColor = look.warn ? WARN.needle : look.hud;
        hub.style.borderColor = look.hud;

        return {
            node: node, needle: needle, angle: null,
            point: function (share) {
                const angle = Math.round((spec.from + sweep * Math.max(0, Math.min(1.02, share))) * 2) / 2;

                if (angle === this.angle) { return; }

                this.angle = angle;
                needle.style.transform = "rotate(" + angle + "deg)";
            }
        };
    };

    /** Gauges: the tachometer, with the gear in it. Its marks follow the car's rev limit. */
    const tach = function (box, look, wants, limit) {
        const thousands = Math.max(4, Math.ceil(limit / 1000));
        const one = dial(box, look, {
            from: -130, to: 130, marks: thousands * 2, every: 2, redFrom: 0.88,
            label: function (share) { return String(Math.round(share * thousands)); }
        });
        const letter = div(one.node, "kh-dial-gear kh-text");
        const caption = div(one.node, "kh-dial-caption kh-text");

        caption.textContent = "x1000";

        return {
            w: 6.6, h: 6.6, node: one.node, flash: null,
            update: function (now, at) {
                const flash = wants.shift && (now.shift || now.limiter) && now.running && flicker(at, SHIFT_MS);

                one.point(now.revs);
                put(letter, "text", wants.gear ? gearOf(now) : "");

                if (flash !== this.flash) {
                    this.flash = flash;
                    ACEUIAppLoader.dom.setClass(one.node, "kh-shifting", flash);
                    put(letter, "color", flash && look.warn ? WARN.red : "");
                }
            }
        };
    };

    /** Gauges: the speedometer, with the speed in digits too. */
    const speedo = function (box, look, wants) {
        const top = look.us ? 160 : 260;
        const one = dial(box, look, {
            from: -130, to: 130, marks: top / 10, every: 2, font: 5,
            label: function (share) { return String(Math.round(share * top)); }
        });
        const digits = div(one.node, "kh-dial-digits kh-text");
        const unit = div(one.node, "kh-dial-caption kh-text");

        unit.textContent = look.us ? "MPH" : "KM/H";

        return {
            w: 6.6, h: 6.6, node: one.node,
            update: function (now) {
                const speed = now.ms * (look.us ? MPH_PER_MS : KMH_PER_MS);

                one.point(speed / top);
                put(digits, "text", wants.speed ? String(Math.round(speed)) : "");
            }
        };
    };

    /** Gauges: a small half dial, E to F or C to H. */
    const smallDial = function (box, look, icon, ends) {
        const node = div(box, "kh-piece kh-small");
        const one = dial(node, look, { from: -70, to: 70, marks: 4, every: 2 });
        const sign = div(node, "kh-small-icon");
        const left = div(node, "kh-small-end kh-text");
        const right = div(node, "kh-small-end kh-text");

        one.node.className = "kh-layer kh-small-face";
        sign.innerHTML = icons.svg(icon, look.hud);
        left.textContent = ends[0];
        right.textContent = ends[1];
        left.style.left = "0.15em";
        right.style.left = "4.85em";

        return { w: 3.6, h: 2.9, node: node, one: one };
    };

    /** TC, ABS and ESC: the real lights, with the level beside them. */
    const aids = function (box, look, across, has) {
        const node = div(box, "kh-piece kh-aids");
        const rows = [];

        AIDS.forEach(function (aid, index) {
            if (!has[index]) { return; }

            const row = div(node, "kh-aid");
            const place = rows.length;
            const it = lamp(row, aid.icon, [look.hud, look.warn ? WARN.amber : look.hud], look);
            const name = div(row, "kh-aid-name kh-text");
            const level = div(row, "kh-aid-level kh-text");

            name.textContent = aid.label;
            ACEUIAppLoader.dom.setClass(row, "kh-named", Boolean(aid.label));
            row.style.left = across ? (place * 3.5).toFixed(2) + "em" : "0em";
            row.style.top = across ? "0em" : (place * 1.9).toFixed(2) + "em";
            rows.push({ index: index, row: row, lamp: it, level: level, was: null, changedAt: 0, actingAt: 0 });
        });

        return {
            w: across ? Math.max(1, rows.length) * 3.5 - 0.3 : 3.4,
            h: across ? 1.8 : Math.max(1, rows.length) * 1.9 - 0.1,
            node: node, count: rows.length,
            update: function (now, at, state) {
                const always = get("aids") === "always" || state.showAll;

                rows.forEach(function (one) {
                    const aid = now.aids[one.index];

                    if (one.was !== null && aid.level !== one.was) { one.changedAt = at; }

                    one.was = aid.level;

                    if (aid.acting) { one.actingAt = at; }

                    const acting = at - one.actingAt < ACTING_FOR_MS && now.ms > 1;
                    const changed = at - one.changedAt < CHANGED_FOR_MS;
                    const off = aid.level === 0;

                    put(one.level, "text", off ? "OFF" : String(Math.round(aid.level)));
                    put(one.level, "color", off && look.warn ? WARN.amber : "");
                    quiet(one.row, !(always || acting || changed));
                    light(one.lamp, acting ? (flicker(at, FLICKER_MS) ? 1 : -1) : (off ? 1 : 0));
                });
            }
        };
    };

    /** The four tires, seen from above. */
    const tires = function (box, look) {
        const node = div(box, "kh-piece kh-tires");
        const four = [[0, 0], [1.5, 0], [0, 2.2], [1.5, 2.2]].map(function (spot) {
            const tire = div(node, "kh-tire");
            const edge = div(tire, "kh-tire-edge");
            const fill = div(tire, "kh-tire-fill");

            tire.style.left = spot[0] + "em";
            tire.style.top = spot[1] + "em";
            edge.style.borderColor = "rgba(" + rgb(look.hud) + ", " + Math.min(1, look.unlit * 2.5).toFixed(2) + ")";

            return { tire: tire, fill: fill };
        });

        return {
            w: 2.8, h: 4.2, node: node,
            update: function (now, at, state) {
                const always = get("tires") === "always" || state.showAll;
                const memory = state.memory;

                four.forEach(function (one, index) {
                    const tire = now.tires[index];
                    const flat = latched(memory, "flat" + index, tire.pressure, FLAT, FLAT + 0.05);
                    const cold = latched(memory, "cold" + index, tire.heat, COLD_TIRE - 0.05, COLD_TIRE);
                    const hot = latched(memory, "hot" + index, tire.heat, HOT_TIRE + 0.05, HOT_TIRE);
                    const color = flat ? (look.warn ? WARN.red : look.hud) : tireColor(tire.heat, look);
                    const shown = tire.known && (always || cold || hot) && (!flat || flicker(at, 600));

                    put(one.fill, "backgroundColor", color);
                    put(one.fill, "opacity", shown || flat && flicker(at, 600) ? "0.9" : "0");
                });
            }
        };
    };

    const fuelText = function (now, look) {
        if (now.electric) { return [Math.round(now.charge * 100) + "%", ""]; }

        const left = look.us ? (now.liters * GAL_PER_L).toFixed(1) + " gal" : now.liters.toFixed(1) + " L";
        const reach = now.kmPerLiter > 0 && now.kmPerLiter < 100 ? now.liters * now.kmPerLiter : 0;

        return [left, reach > 0 ? Math.round(look.us ? reach * MI_PER_KM : reach) + (look.us ? " mi" : " km") : ""];
    };

    const fuelLow = function (now, memory) {
        const share = now.electric ? now.charge : now.share;

        return { low: share > 0 && latched(memory, "low", share, LOW_FUEL, LOW_FUEL + 0.03), last: share > 0 && share < LAST_FUEL, share: share };
    };

    const cleanFuel = function (box, look) {
        const node = div(box, "kh-piece kh-info");
        const it = lamp(node, "fuel", [look.hud, look.warn ? WARN.amber : look.hud, look.warn ? WARN.red : look.hud], look);
        const value = div(node, "kh-info-value kh-text");
        const reach = div(node, "kh-info-small kh-text");

        return {
            w: 4.8, h: 1.9, node: node,
            update: function (now, at, state) {
                const fuel = fuelLow(now, state.memory);
                const words = fuelText(now, look);
                const always = get("fuel") === "always" || state.showAll;

                put(value, "text", words[0]);
                put(reach, "text", words[1]);
                quiet(node, !(always || fuel.low));
                light(it, fuel.last ? (flicker(at, 1000) ? 2 : -1) : (fuel.low ? 1 : 0));
            }
        };
    };

    const tempLevel = function (now, memory) {
        return {
            hot: latched(memory, "hot", now.water, HOT_C, HOT_C - 4),
            cold: now.running && latched(memory, "cold", now.water, COLD_C, COLD_C + 4)
        };
    };

    const degrees = function (celsius, look) {
        return Math.round(look.us ? celsius * 1.8 + 32 : celsius) + "\u00b0" + (look.us ? "F" : "C");
    };

    const cleanTemp = function (box, look) {
        const node = div(box, "kh-piece kh-info");
        const it = lamp(node, "temperature", [look.hud, look.warn ? WARN.blue : look.hud, look.warn ? WARN.red : look.hud], look);
        const value = div(node, "kh-info-value kh-text");

        return {
            w: 4.8, h: 1.9, node: node,
            update: function (now, at, state) {
                const level = tempLevel(now, state.memory);
                const always = get("temp") === "always" || state.showAll;

                put(value, "text", now.waterKnown ? degrees(now.water, look) : "");
                quiet(node, !(always || level.hot || level.cold));
                light(it, level.hot ? 2 : (level.cold ? 1 : 0));
            }
        };
    };

    const gaugeFuel = function (box, look) {
        const small = smallDial(box, look, "fuel", ["E", "F"]);

        return {
            w: small.w, h: small.h, node: small.node,
            update: function (now, at, state) {
                const fuel = fuelLow(now, state.memory);

                small.one.point(fuel.share);
                quiet(small.node, !(get("fuel") === "always" || state.showAll || fuel.low));
                ACEUIAppLoader.dom.setClass(small.node, "kh-warning", look.warn && fuel.low && (!fuel.last || flicker(at, 1000)));
            }
        };
    };

    const gaugeTemp = function (box, look) {
        const small = smallDial(box, look, "temperature", ["C", "H"]);

        return {
            w: small.w, h: small.h, node: small.node,
            update: function (now, at, state) {
                const level = tempLevel(now, state.memory);

                small.one.point((now.water - 40) / 90);       // 104 F to 266 F, the needle upright at 185 F
                quiet(small.node, !(get("temp") === "always" || state.showAll || level.hot || level.cold));
                ACEUIAppLoader.dom.setClass(small.node, "kh-warning", look.warn && level.hot);
                ACEUIAppLoader.dom.setClass(small.node, "kh-cold", look.warn && level.cold);
            }
        };
    };

    /** A dot in a circle: the pull of the car, seen from above, braking at the top. */
    const gForce = function (box, look) {
        const node = div(box, "kh-piece kh-g");
        const rings = div(node, "kh-layer");
        const dot = div(node, "kh-g-dot");
        const value = div(node, "kh-g-value kh-text");

        rings.innerHTML = svg(36, stroke("M2 18 A16 16 0 1 1 34 18 A16 16 0 1 1 2 18", look.hud, 0.7)
            + stroke("M10.7 18 A7.3 7.3 0 1 1 25.3 18 A7.3 7.3 0 1 1 10.7 18", look.hud, 0.5)
            + stroke("M18 4 V32 M4 18 H32", look.hud, 0.4));
        rings.style.opacity = String(Math.min(1, 0.35 + look.unlit * 2));
        dot.style.backgroundColor = look.warn ? WARN.needle : look.hud;

        return {
            w: 3.6, h: 3.6, node: node,
            update: function (now, at, state) {
                const per = state.gInMetres ? 1 / G : 1;
                const side = now.g.x * per;
                const ahead = now.g.z * per;
                const pull = Math.sqrt(side * side + ahead * ahead);
                const reach = Math.min(1, pull / (get("g_range") || 1)) / Math.max(pull, 0.0001);

                put(dot, "left", (1.55 + side * reach * 1.6).toFixed(2) + "em");
                // the game's z is positive when you accelerate: braking moves the dot up, as on a G meter
                put(dot, "top", (1.55 + ahead * reach * 1.6).toFixed(2) + "em");
                put(value, "text", pull.toFixed(1));
            }
        };
    };

    const pedals = function (box, look) {
        const node = div(box, "kh-piece kh-pedals");
        // brake on the left, throttle on the right, where your feet are
        const bars = [look.warn ? WARN.red : look.hud, look.warn ? "#2fd673" : look.hud].map(function (color, index) {
            const track = div(node, "kh-pedal");
            const fill = div(track, "kh-pedal-fill");

            track.style.left = (index * 0.6) + "em";
            track.style.backgroundColor = "rgba(" + rgb(look.hud) + ", " + look.unlit.toFixed(2) + ")";
            fill.style.backgroundColor = color;

            return fill;
        });

        return {
            w: 1.0, h: 4.0, node: node,
            update: function (now) {
                put(bars[0], "height", Math.round(now.brake * 100) + "%");
                put(bars[1], "height", Math.round(now.gas * 100) + "%");
            }
        };
    };

    // ---- Retro: the digital dash of the 80s -----------------------------------------
    //
    // Seven-segment digits with the unlit "8" faintly behind them, and bar graphs, like a vacuum fluorescent display.

    const SEGMENTS = (function () {
        const t = 1.7;
        const g = 0.45;
        const across = function (x1, x2, y) {
            return [[x1, y], [x1 + t / 2, y - t / 2], [x2 - t / 2, y - t / 2], [x2, y], [x2 - t / 2, y + t / 2], [x1 + t / 2, y + t / 2]];
        };
        const down = function (x, y1, y2) {
            return [[x, y1], [x + t / 2, y1 + t / 2], [x + t / 2, y2 - t / 2], [x, y2], [x - t / 2, y2 - t / 2], [x - t / 2, y1 + t / 2]];
        };
        const L = 1.6;
        const Rt = 10.4;
        const T = 1.6;
        const M = 10;
        const B = 18.4;
        const shapes = {
            a: across(L + g, Rt - g, T), b: down(Rt, T + g, M - g), c: down(Rt, M + g, B - g), d: across(L + g, Rt - g, B),
            e: down(L, M + g, B - g), f: down(L, T + g, M - g), g: across(L + g, Rt - g, M)
        };

        Object.keys(shapes).forEach(function (key) {
            shapes[key] = shapes[key].map(function (p) { return p[0].toFixed(2) + "," + p[1].toFixed(2); }).join(" ");
        });

        return shapes;
    }());

    const DIGITS = {
        "0": "abcdef", "1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg", "5": "acdfg", "6": "acdefg", "7": "abc", "8": "abcdefg",
        "9": "abcdfg", "-": "g", N: "ceg", R: "eg", P: "abefg", " ": ""
    };

    const segmentSvg = function (lit, color) {
        return "<svg viewBox=\"0 0 12 20\"><g transform=\"skewX(-6) translate(1 0)\">" + lit.split("").map(function (key) {
            return "<polygon points=\"" + SEGMENTS[key] + "\" fill=\"" + color + "\"/>";
        }).join("") + "</g></svg>";
    };

    /** A row of seven-segment digits; `show(text)` lights them, right-aligned. */
    const sevenSegment = function (parent, look, count, height) {
        const node = div(parent, "kh-segments");
        const width = height * 0.6;
        const digits = [];

        for (let i = 0; i < count; i += 1) {
            const one = div(node, "kh-digit");
            const ghost = div(one, "kh-digit-layer");
            const lit = div(one, "kh-digit-layer");

            one.style.left = (i * width).toFixed(2) + "em";
            one.style.width = width.toFixed(2) + "em";
            one.style.height = height + "em";
            ghost.innerHTML = segmentSvg(DIGITS["8"], look.hud);
            ghost.style.opacity = String(Math.max(0.04, look.unlit * 0.6));
            digits.push({ lit: lit, shown: null });
        }

        return {
            node: node, width: count * width,
            show: function (value) {
                const text = String(value).toUpperCase();
                const padded = text.length >= count ? text.slice(-count) : new Array(count - text.length + 1).join(" ") + text;

                digits.forEach(function (one, index) {
                    const char = padded.charAt(index);

                    if (one.shown === char) { return; }

                    one.shown = char;
                    one.lit.innerHTML = segmentSvg(DIGITS[char] || "", look.hud);
                });
            }
        };
    };

    const retroSpeed = function (box, look) {
        const node = div(box, "kh-piece kh-retro-speed");
        const digits = sevenSegment(node, look, 3, 3.2);
        const unit = div(node, "kh-retro-label kh-text");

        unit.textContent = look.us ? "MPH" : "KM/H";

        return {
            w: digits.width, h: 4.1, node: node,
            update: function (now) { digits.show(Math.round(now.ms * (look.us ? MPH_PER_MS : KMH_PER_MS))); }
        };
    };

    const retroGear = function (box, look) {
        const node = div(box, "kh-piece kh-retro-gear");
        const digit = sevenSegment(node, look, 1, 3.2);
        const label = div(node, "kh-retro-label kh-text");

        label.textContent = "GEAR";

        return {
            w: Math.max(2.2, digit.width), h: 4.1, node: node,
            update: function (now) { digit.show(gearOf(now).slice(-1)); }
        };
    };

    /** The rev counter as a bar graph that climbs, like a 1980s digital dash. */
    const retroTach = function (box, look, wants, limit) {
        const node = div(box, "kh-piece kh-retro-tach");
        const count = 32;
        const step = 0.25;
        const bars = [];
        const red = look.warn ? WARN.red : look.hud;
        const thousands = Math.max(4, Math.ceil(limit / 1000));

        for (let i = 0; i < count; i += 1) {
            const bar = div(node, "kh-bar");
            const tall = 0.5 + 2.3 * Math.pow(i / (count - 1), 1.4);
            const hot = i / count >= 0.86;

            bar.style.left = (i * step).toFixed(2) + "em";
            bar.style.top = (2.9 - tall).toFixed(2) + "em";
            bar.style.height = tall.toFixed(2) + "em";
            bar.style.backgroundColor = hot ? red : look.hud;
            bar.style.opacity = String(Math.max(0.05, look.unlit * 0.6));
            bars.push({ bar: bar, hot: hot, lit: null, flash: null });
        }

        for (let k = 0; k <= thousands; k += 1) {
            const mark = div(node, "kh-retro-mark kh-text");

            mark.textContent = String(k);
            mark.style.left = ((k / thousands) * count * step / 0.45 - 0.6).toFixed(2) + "em";      // in its own em
        }

        const caption = div(node, "kh-retro-label kh-text");

        caption.textContent = "RPM x1000";

        return {
            w: count * step, h: 4.1, node: node,
            update: function (now, at) {
                const lit = Math.round(Math.min(1, now.revs) * count);
                const flash = wants.shift && (now.shift || now.limiter) && now.running && flicker(at, SHIFT_MS);
                const faint = String(Math.max(0.05, look.unlit * 0.6));

                bars.forEach(function (one, index) {
                    const on = index < lit;

                    if (one.lit !== on) {
                        one.lit = on;
                        one.bar.style.opacity = on ? "1" : faint;
                    }

                    if (one.flash !== flash) {
                        one.flash = flash;
                        one.bar.style.backgroundColor = flash ? red : (one.hot ? red : look.hud);
                    }
                });
            }
        };
    };

    /** Fuel or engine temp as a row of ten bars, with its name. */
    const retroBar = function (box, look, what) {
        const node = div(box, "kh-piece kh-retro-bar");
        const name = div(node, "kh-retro-name kh-text");
        const bars = [];

        name.textContent = what === "fuel" ? "FUEL" : "TEMP";

        for (let i = 0; i < 10; i += 1) {
            const bar = div(node, "kh-bar kh-bar-flat");

            bar.style.left = (2.3 + i * 0.3).toFixed(2) + "em";
            bars.push(bar);
        }

        return {
            w: 5.3, h: 1.4, node: node,
            update: function (now, at, state) {
                let share = 0;
                let warn = "";
                let shown = get(what) === "always" || state.showAll;

                if (what === "fuel") {
                    const fuel = fuelLow(now, state.memory);

                    share = fuel.share;
                    warn = fuel.last ? (flicker(at, 1000) ? WARN.red : "") : (fuel.low ? WARN.amber : "");
                    shown = shown || fuel.low;
                } else {
                    const level = tempLevel(now, state.memory);

                    share = (now.water - 40) / 90;
                    warn = level.hot ? WARN.red : (level.cold ? WARN.blue : "");
                    shown = shown || level.hot || level.cold;
                }

                const lit = Math.max(0, Math.min(10, Math.round(share * 10)));
                const color = warn && look.warn ? warn : look.hud;

                bars.forEach(function (bar, index) {
                    put(bar, "backgroundColor", color);
                    put(bar, "opacity", index < lit ? "1" : String(Math.max(0.05, look.unlit * 0.6)));
                });
                put(name, "color", warn && look.warn ? warn : "");
                quiet(node, !shown);
            }
        };
    };

    // ---- the layout ----------------------------------------------------------------

    const GAP = 0.7;
    const PAD = 0.6;

    /**
     * Which pieces go where. A row is a list of slots; a slot that is a list stacks its pieces.
     * Names a style doesn't have, or the player switched off, are skipped.
     */
    const COMPACT = [["pedals", "revs", "speed", "gear"], ["aids", "tires", ["fuel", "temp"], "g"]];

    /** The player's order, in one row; fuel and engine temp side by side stack. A piece added in a later version goes last. */
    const ordered = function () {
        const known = ORDER.map(function (item) { return item.key; });
        const chosen = (Array.isArray(get("order")) ? get("order") : []).filter(function (key) { return known.indexOf(key) >= 0; });
        const all = chosen.concat(known.filter(function (key) { return chosen.indexOf(key) < 0; }));
        const row = [];

        all.forEach(function (key) {
            const last = row[row.length - 1];
            const pair = (key === "fuel" && last === "temp") || (key === "temp" && last === "fuel");

            if (pair) { row[row.length - 1] = [last, key]; } else { row.push(key); }
        });

        return [row];
    };

    const lookOf = function () {
        return {
            hud: HUD_COLORS[get("color")] || HUD_COLORS.white,
            warn: Boolean(get("warn")),
            glow: get("glow") / 100,
            unlit: get("unlit") / 100,
            us: get("units") !== "metric",
            style: ["gauges", "retro"].indexOf(get("style")) >= 0 ? get("style") : "clean"
        };
    };

    /** What this car has, as text: when that changes the HUD is drawn again. */
    const carOf = function (state) {
        const now = state.now;

        if (!now || !get("fit")) { return "any"; }

        return now.aids.map(function (aid) { return aid.has ? "1" : "0"; }).join("") + (now.electric ? "e" : "") + "/" + state.limit;
    };

    /**
     * The arch: a gentle curve through the middle of each piece, its ends `height` em lower than the middle
     * (or higher, bent the other way). `drop(x)` is how far down a piece goes, `lean(x)` how far it tilts.
     */
    const arching = function (width) {
        const bend = get("bend") / 100;
        const rise = Math.abs(bend) * width * 0.14;
        const half = Math.max(1, width / 2);
        const across = function (x) { return Math.max(-1, Math.min(1, (x - half) / half)); };

        return {
            height: rise,
            drop: function (x) {
                const u = across(x);

                return bend >= 0 ? rise * u * u : rise * (1 - u * u);
            },
            lean: function (x) {
                return Math.atan(2 * rise * across(x) / half) * 180 / Math.PI * (bend >= 0 ? 1 : -1);
            }
        };
    };

    const arrange = function (state) {
        const look = lookOf();
        const now = state.now;
        const fit = get("fit") && now && !state.showAll;
        const wants = { speed: get("speed"), gear: get("gear"), revs: get("revs"), shift: get("shift") };
        const has = AIDS.map(function (aid, index) { return !fit || now.aids[index].has; });
        const layout = get("layout");
        const across = layout === "stack";
        const gauges = look.style === "gauges";
        const retro = look.style === "retro";
        const makers = {
            speed: function () {
                if (gauges) { return wants.speed ? speedo(state.box, look, wants) : null; }

                if (retro) { return wants.speed ? retroSpeed(state.box, look) : null; }

                return wants.speed || wants.revs ? cleanSpeed(state.box, look, wants) : null;
            },
            revs: function () {
                if (!wants.revs) { return null; }

                if (retro) { return retroTach(state.box, look, wants, state.limit); }

                return gauges ? tach(state.box, look, wants, state.limit) : null;
            },
            gear: function () {
                if (!wants.gear || (gauges && wants.revs)) { return null; }

                return retro ? retroGear(state.box, look) : cleanGear(state.box);
            },
            aids: function () {
                if (get("aids") === "off" || !has.some(Boolean)) { return null; }

                return aids(state.box, look, across, has);
            },
            tires: function () { return get("tires") === "off" ? null : tires(state.box, look); },
            fuel: function () {
                if (get("fuel") === "off") { return null; }

                if (retro) { return retroBar(state.box, look, "fuel"); }

                return look.style === "gauges" && !(fit && now.electric) ? gaugeFuel(state.box, look) : cleanFuel(state.box, look);
            },
            temp: function () {
                if (get("temp") === "off" || (fit && now.electric)) { return null; }

                if (retro) { return retroBar(state.box, look, "temp"); }

                return look.style === "gauges" ? gaugeTemp(state.box, look) : cleanTemp(state.box, look);
            },
            g: function () { return get("g") ? gForce(state.box, look) : null; },
            pedals: function () { return get("pedals") ? pedals(state.box, look) : null; }
        };

        ACEUIAppLoader.dom.clear(state.box);
        state.pieces = [];
        state.look = look;

        const rows = (across ? COMPACT : ordered()).map(function (row) {
            const slots = row.map(function (slot) {
                const names = Array.isArray(slot) ? slot : [slot];
                const made = names.map(function (name) { return makers[name](); }).filter(Boolean);

                return made.length ? {
                    pieces: made,
                    w: Math.max.apply(null, made.map(function (one) { return one.w; })),
                    h: made.reduce(function (sum, one) { return sum + one.h; }, 0) + (made.length - 1) * 0.3
                } : null;
            }).filter(Boolean);

            return {
                slots: slots,
                w: slots.reduce(function (sum, slot) { return sum + slot.w; }, 0) + Math.max(0, slots.length - 1) * GAP,
                h: slots.length ? Math.max.apply(null, slots.map(function (slot) { return slot.h; })) : 0
            };
        }).filter(function (row) { return row.slots.length; });

        const width = rows.length ? Math.max.apply(null, rows.map(function (row) { return row.w; })) : 4;
        const arch = layout === "arch" ? arching(width) : null;
        let y = PAD;

        rows.forEach(function (row) {
            let x = PAD + (width - row.w) / 2;

            row.slots.forEach(function (slot) {
                const middle = x + slot.w / 2 - PAD;
                const drop = arch ? arch.drop(middle) : 0;
                const lean = arch && get("lean") ? arch.lean(middle) : 0;
                let top = y + drop + (row.h - slot.h) / 2;

                slot.pieces.forEach(function (piece) {
                    piece.node.style.left = (x + (slot.w - piece.w) / 2).toFixed(2) + "em";
                    piece.node.style.top = top.toFixed(2) + "em";
                    piece.node.style.width = piece.w + "em";
                    piece.node.style.height = piece.h + "em";
                    piece.node.style.transform = lean ? "rotate(" + lean.toFixed(1) + "deg)" : "";
                    top += piece.h + 0.3;
                    state.pieces.push(piece);
                });
                x += slot.w + GAP;
            });
            y += row.h + GAP + (arch ? arch.height : 0);
        });

        const glow = look.glow;

        state.box.style.color = look.hud;
        state.lit = null;       // the brightness is the loop's: it follows the ignition
        state.box.style.textShadow = glow > 0 ? "0 0 " + (0.15 + glow * 0.35).toFixed(2) + "em rgba(" + rgb(look.hud) + ", " + (glow * 0.8).toFixed(2) + ")" : "none";
        state.back.style.opacity = String(get("dark") / 100);
        state.root.style.width = (width + PAD * 2).toFixed(2) + "em";
        state.root.style.height = (y - GAP + PAD).toFixed(2) + "em";
        ACEUIAppLoader.dom.setClass(state.root, "kh-gauges", look.style === "gauges");
        ACEUIAppLoader.dom.setClass(state.root, "kh-retro", look.style === "retro");
        state.carKey = carOf(state);
        state.speedHeight = rows.length ? rows[0].h : 6.6;
        state.mapDirty = true;
    };

    // ---- the game's own HUD --------------------------------------------------------

    const GAME_PARTS = [
        { key: "hide_speedo", hotkey: "speedo_key", tag: "ks-hudspeedo-radial" },
        { key: "hide_tyres", hotkey: "tyres_key", tag: "ks-hudtyres" }
    ];

    /** Hidden rather than removed, the way KS Hide Map does it: the game's pieces keep working underneath. */
    const hideGameParts = function (state) {
        state.hiding.textContent = GAME_PARTS.filter(function (part) { return get(part.key); }).map(function (part) {
            return part.tag + ", " + part.tag + " * { visibility: hidden !important; pointer-events: none !important; }";
        }).join("\n");
    };

    /**
     * The map: the game's own free roam mini map, moved beside the HUD. It measures itself when it starts, so
     * after a change of size it is started again the way the game does it after a change of screen size.
     */
    const placeMap = function (state, at) {
        const map = document.querySelector("ks-hud-minimap");
        const on = Boolean(get("map")) && Boolean(map) && !state.root.classList.contains("kh-no-car");

        if (!on) {
            unhookMap(state);

            if (state.mapRule) {
                state.mapRule = "";
                state.mapStyle.textContent = "";
                restartMap(state, map);
            }

            return;
        }

        const box = state.root.getBoundingClientRect();
        const holder = map.offsetParent || document.body;
        const origin = holder.getBoundingClientRect();
        const em = box.height / Math.max(1, parseFloat(state.root.style.height) || 1);
        const side = Math.round(state.speedHeight * em * get("map_size") / 100);
        const where = get("map_side");
        const gap = GAP * em;
        let x = box.left - side - gap;
        let y = box.top + (box.height - side) / 2;

        if (where === "right") { x = box.right + gap; }

        if (where === "below") { x = box.left + (box.width - side) / 2; y = box.bottom + gap; }

        const shape = get("map_shape");
        // the game fades the edge of its map with a round mask; Round and Square draw their own edge instead
        const rule = "ks-hud-minimap { left: " + Math.round(x - origin.left) + "px !important; top: " + Math.round(y - origin.top) + "px !important; "
            + "width: " + side + "px !important; height: " + side + "px !important; "
            + "border-radius: " + (shape === "square" ? "0.6rem" : "50%") + " !important; opacity: " + (get("map_bright") / 100).toFixed(2) + " !important; }"
            + (shape === "soft" ? "" : "\nks-hud-minimap .minimap-body { mask-image: none !important; }");

        hookMap(state, map);

        if (rule === state.mapRule) { return; }

        const redraw = side !== state.mapSide || shape !== state.mapShape;

        state.mapRule = rule;
        state.mapSide = side;
        state.mapShape = shape;
        state.mapStyle.textContent = rule;

        if (redraw) { restartMap(state, map); }

        state.mapAt = at;
    };

    /**
     * The map's zoom: the game sets it from your speed every frame. Ours replaces it, the player's zoom times the
     * game's zoom-out at speed, and the wheel over the map changes it. Undone when the map is off again.
     */
    const zoomOf = function (map) {
        const speedy = get("map_speedzoom") !== false;
        const speed = window.ModelCurrentCar ? Math.abs(number(window.ModelCurrentCar.display_speed_ms)) : 0;
        const from = map.minZoomSpeed || 2.77;
        const to = map.maxZoomSpeed || 24.72;
        const out = speedy ? 1 + 0.5 * Math.max(0, Math.min(1, (speed - from) / (to - from))) : 1;

        return out * 100 / Math.max(10, get("map_zoom") || 100);
    };

    const hookMap = function (state, map) {
        if (state.mapEl === map) { return; }

        unhookMap(state);

        const clicks = { at: 0 };
        const onWheel = function (e) {
            // this engine sends a positive deltaY for the wheel turned up, the other way round from a browser
            const up = e.deltaY > 0;
            const zoom = (get("map_zoom") || 100) * (up ? ZOOM_NOTCH : 1 / ZOOM_NOTCH);

            ACEUIAppLoader.settings.set(NAME, "map_zoom", Math.round(Math.max(40, Math.min(300, zoom)) / 5) * 5);
            e.preventDefault();
            e.stopPropagation();
        };
        const onDown = function (e) {
            if (e.button !== 0 || get("map_dblclick") === false) { return; }

            const at = Date.now();

            if (at - clicks.at < DOUBLE_CLICK_MS) {
                clicks.at = 0;
                openWorldMap();
            } else {
                clicks.at = at;
            }
        };

        try {
            Object.defineProperty(map, "targetScale", {
                configurable: true,
                get: function () { return zoomOf(map); },
                set: function () { /* the game's own zoom from speed: ours wins */ }
            });
        } catch (e) {
            me.log("the map's zoom can't be changed: " + ACEUIAppLoader.errorText(e));
        }

        map.addEventListener("wheel", onWheel);
        map.addEventListener("mousedown", onDown);
        state.mapEl = map;
        state.mapUnhook = function () {
            map.removeEventListener("wheel", onWheel);
            map.removeEventListener("mousedown", onDown);

            try {
                delete map.targetScale;
                map.targetScale = 1;
            } catch (ignore) { /* the map is gone */ }
        };
        me.log("map hooked: zoom " + get("map_zoom") + "%");
    };

    const unhookMap = function (state) {
        if (state.mapUnhook) { state.mapUnhook(); }

        state.mapUnhook = null;
        state.mapEl = null;
    };

    /** The game's world map, opened the way its own key does. */
    const openWorldMap = function () {
        const hud = document.querySelector("ks-hud-freeroam");

        if (hud && typeof hud.onEvaluateUIActions === "function") {
            me.log("opening the world map");
            hud.onEvaluateUIActions({ detail: "openmap" });
        } else {
            me.log("no world map here: free roam only");
        }
    };

    const restartMap = function (state, map) {
        if (!map || typeof map.initMap !== "function" || !map.mapTiles) { return; }

        window.setTimeout(function () {
            try {
                map.tileElements = [];
                map.tileMap = {};
                map.mapTiles.textContent = "";
                map.initMap(false, function () { map.centerOnPlayer(); });
            } catch (e) {
                me.log("the map could not be resized: " + ACEUIAppLoader.errorText(e));
            }
        }, 60);
    };

    // ---- the loop ------------------------------------------------------------------

    const report = function (state, now, at) {
        state.reported = at;
        me.log("speed " + now.ms.toFixed(1) + " m/s, rpm " + Math.round(now.rpm) + " (" + now.revs.toFixed(2) + ", limit " + state.limit + "), gear " + now.gear
            + ", aids " + now.aids.map(function (aid) { return (aid.has ? aid.level : "-") + (aid.acting ? "!" : ""); }).join("/")
            + ", tires " + now.tires.map(function (tire) { return tire.heat.toFixed(2) + "@" + tire.pressure.toFixed(2); }).join(" ")
            + ", fuel " + now.liters.toFixed(1) + " L " + now.share.toFixed(2) + " " + now.kmPerLiter.toFixed(1) + " km/L"
            + ", water " + now.water + ", g " + now.g.x.toFixed(2) + "/" + now.g.y.toFixed(2) + "/" + now.g.z.toFixed(2)
            + (state.gInMetres ? " (m/s2)" : ""));
    };

    /** The rev limit, worked out from the RPM and its share: the game doesn't say it. */
    const learnLimit = function (state, now) {
        if (now.revs < 0.35 || now.rpm < 1500) { return; }

        const limit = Math.round(now.rpm / now.revs / 500) * 500;

        if (limit > state.limit && limit < 20000) { state.limit = limit; }
    };

    /**
     * The game's distance per liter is the one of this very moment: 30 at a cruise, 2 at full throttle. The
     * range uses an average of the last minute or so of driving instead, so it doesn't jump around.
     */
    const smoothEconomy = function (state, now) {
        if (now.ms > 3 && now.kmPerLiter > 0 && now.kmPerLiter < 100) {
            state.economy = state.economy ? state.economy + (now.kmPerLiter - state.economy) * 0.002 : now.kmPerLiter;
        }

        now.kmPerLiter = state.economy;
    };

    const WAKE_MS = 1400;

    /**
     * Dim with the ignition off, bright once it's on, and the RPM sweeping up and back down as you switch it on.
     * The brightness fades: see .kh-box in the stylesheet.
     */
    const wake = function (state, now, at, showing) {
        const on = showing || now.ignition;

        if (on && state.ignition === false && get("wake")) { state.wakeAt = at; }

        state.ignition = on;

        const lit = String((on ? get("bright") : get("bright_off")) / 100);

        if (lit !== state.lit) {
            state.lit = lit;
            state.box.style.opacity = lit;
        }

        const into = (at - state.wakeAt) / WAKE_MS;

        if (into >= 0 && into < 1) { now.revs = Math.max(now.revs, Math.sin(into * Math.PI)); }
    };

    const tick = function (state) {
        const at = Date.now();

        if (at - state.sampled < SAMPLE_MS) { return; }

        state.sampled = at;

        const car = window.ModelCurrentCar;
        const mine = Boolean(car && car.has_focused_car && car.is_player_car !== false && car.low_frequency);
        const showing = at < state.showUntil;

        if (state.showAll !== showing) {
            state.showAll = showing;
            arrange(state);
        }

        ACEUIAppLoader.dom.setClass(state.root, "kh-no-car", !mine && !showing);

        if (mine && state.percar) { state.percar.tick(car, at); }

        if (at - state.mapAt > MAP_MS || state.mapDirty) {
            state.mapDirty = false;
            state.mapAt = at;
            placeMap(state, at);
        }

        if (!mine && !showing) { return; }

        const now = showing ? pretend(at) : read(car);

        if (!showing) {
            learnLimit(state, now);
            smoothEconomy(state, now);

            if (Math.abs(now.g.x) > 4 || Math.abs(now.g.z) > 4 || Math.abs(now.g.y) > 4) { state.gInMetres = true; }
        }

        if (state.limit !== state.drawnLimit && state.look && state.look.style !== "clean") { state.drawnLimit = state.limit; state.now = now; arrange(state); }

        state.now = now;

        if (!showing && carOf(state) !== state.carKey) { arrange(state); }

        wake(state, now, at, showing);

        if (!ACEUIAppLoader.hudHidden()) {
            state.pieces.forEach(function (piece) { piece.update(now, at, state); });
        }

        if (!showing && at - state.reported > REPORT_MS) { report(state, now, at); }
    };

    const attach = function (root) {
        const at = Date.now();
        const state = {
            root: root, box: null, back: null, pieces: [], now: null, look: null, memory: {}, carKey: "",
            sampled: 0, reported: at - REPORT_MS + 15000, showUntil: 0, showAll: false,
            limit: 7000, drawnLimit: 7000, gInMetres: false, economy: 0, ignition: null, wakeAt: -1e9, lit: null,
            hiding: document.createElement("style"), mapStyle: document.createElement("style"),
            mapRule: "", mapSide: 0, mapShape: "", mapEl: null, mapUnhook: null, mapAt: 0, mapDirty: true, speedHeight: 6.6
        };

        root.innerHTML = "";
        root.classList.add("ks-hud");
        state.back = div(root, "kh-back");
        state.box = div(root, "kh-box");
        document.head.appendChild(state.hiding);
        document.head.appendChild(state.mapStyle);
        hideGameParts(state);
        arrange(state);
        state.ui = me.panel(root, function () { tick(state); }, {
            onSaved: function (pos) { state.mapDirty = true; if (state.percar) { state.percar.moved(pos); } }
        });
        state.scale = me.scale(root, { min: 0.5, max: 3, step: 0.1 });
        state.percar = percar ? percar.make({ me: me, name: NAME, keys: perCarKeys(), root: root, panel: function () { return state.ui; } }) : null;
        state.off = ACEUIAppLoader.settings.onChange(NAME, function (key) {
            if (state.percar) { state.percar.changed(key); }

            if (key === "page" || key === "per_car" || key === "toggleKey" || key === "speedo_key" || key === "tyres_key") { return; }

            if (key === "hide_speedo" || key === "hide_tyres") { hideGameParts(state); return; }

            if (key.indexOf("map") === 0 || key === "scale") { state.mapDirty = true; return; }

            arrange(state);
        });
        state.unbind = GAME_PARTS.map(function (part) {
            return ACEUIAppLoader.keys.bind(function () { return get(part.hotkey); }, function () {
                ACEUIAppLoader.settings.set(NAME, part.key, !get(part.key));
            });
        });
        wanted.showAll = function () { state.showUntil = Date.now() + SHOW_ALL_MS; };
        wanted.forget = function () { if (state.percar && state.percar.forget()) { me.log("this car uses the shared layout again"); } };
        me.log("on");

        return state;
    };

    const detach = function (state) {
        wanted.showAll = null;
        wanted.forget = null;

        if (state.percar) { state.percar.stop(); }

        if (typeof state.off === "function") { state.off(); }

        state.unbind.forEach(function (unbind) { if (typeof unbind === "function") { unbind(); } });
        state.scale.stop();
        state.ui.stop();
        [state.hiding, state.mapStyle].forEach(function (style) {
            if (style.parentNode) { style.parentNode.removeChild(style); }
        });

        unhookMap(state);

        if (state.mapRule) { restartMap(state, document.querySelector("ks-hud-minimap")); }

        me.log("off");
    };

    me.mount(attach, detach);
    me.toggle(function () { return get("toggleKey"); });
}());
