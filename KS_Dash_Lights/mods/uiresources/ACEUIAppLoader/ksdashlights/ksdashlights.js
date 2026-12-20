/*
 * KS Dash Lights -- the small lights of a real dashboard, in one row you can put anywhere.
 *
 * It only reads what the game's UI already knows about your car, twenty times a second, and switches
 * lights on and off. It never changes anything in the game.
 */
(function () {
    const me = ACEUIAppLoader.app("ksdashlights");
    const icons = ACEUIAppLoader.shared.get("ksdashlights.icons");
    const percar = ACEUIAppLoader.shared.get("ksdashlights.percar");

    const NAME = "ksdashlights";
    const SAMPLE_MS = 50;
    const SAVE_MS = 5000;
    const REPORT_MS = 60000;

    /** What a light can do. */
    const OFF = 0;
    const ON = 1;
    const BLINK = 2;        // like a turn signal, 90 times a minute
    const FLICKER = 3;      // fast, like ABS at work
    const OTHER = 4;        // on, in its second color

    const BLINK_MS = 667;
    const FLICKER_MS = 220;
    const FLICKER_FOR_MS = 450;     // even a short moment of ABS is worth seeing

    /** Switching the ignition on: every warning light comes on one after the other, then goes out again. */
    const CHECK_STEP_MS = 45;
    const CHECK_FOR_MS = 1900;
    const PUMP_FOR_MS = 3200;
    const BELT_FOR_MS = 6000;
    const NEW_TRIP_MS = 60000;      // the ignition off for this long: you get in again
    const AWAY_MS = 600000;         // the page was gone for longer than this: a new drive
    const SHOWN_FOR_MS = 2000;      // a light you just switched on in the settings shows itself

    const COLORS = { green: "#2fd673", blue: "#4a95ff", amber: "#ffac1c", red: "#ff4034", white: "#f4f4f4" };
    const GLOWS = { green: "47, 214, 115", blue: "74, 149, 255", amber: "255, 172, 28", red: "255, 64, 52", white: "244, 244, 244" };

    const KMH_PER_MPH = 1.609344;
    const HOT_C = 100;              // the same limits as the game's own speedometer
    const COLD_C = 60;
    const ICY_C = 4;                // 39 F, where many cars warn
    const LOW_FUEL = 0.12;
    const LAST_FUEL = 0.04;
    const MINOR = 0.24;             // the steps of the game's damage display
    const HIGH = 0.74;

    /** How hot the engine bay got, the same sum KS Car Sounds uses for the ticking and the fan. */
    const HEAT = { idle: 0.15, per_power: 2.5, warming: 100, cooling: 150, off: 240, shows: 0.25 };

    const get = function (key) { return ACEUIAppLoader.settings.get(NAME, key); };

    const SHOW_KEY = "show_";

    // ---- what the car says ---------------------------------------------------------

    const number = function (value) { return typeof value === "number" && isFinite(value) ? value : 0; };

    const of = function (car, part) { return (car.low_frequency && car.low_frequency[part]) || {}; };

    const tires = function (car, key) {
        return [car.tyre_lf, car.tyre_rf, car.tyre_lr, car.tyre_rr].map(function (tire) { return number(tire && tire[key]); });
    };

    const read = function (car) {
        const lights = of(car, "instrumentation");
        const can = of(car, "instrumentation_max_limit");
        const aids = of(car, "electronics");
        const aidsMax = of(car, "electronics_max_limit");
        const aidsSet = of(car, "electronics_is_modifiable");
        const damage = car.car_damage || {};
        const kind = car.low_frequency ? car.low_frequency.engine_type : null;
        const electric = kind === 1 || /elec/i.test(String(kind));
        const has = function (key) { return number(aidsMax[key]) > 0 || number(aids[key]) > 0; };
        const pressures = tires(car, "tyre_normalized_pressure").filter(function (one) { return one > 0; });

        return {
            electric: electric,
            ignition: Boolean(car.is_ignition_on),
            running: Boolean(car.is_engine_running),
            kmh: Math.abs(number(car.display_speed_ms)) * 3.6,
            gas: number(car.gas_percent),
            revs: number(car.rpm_percent),
            left: Boolean(lights.direction_light_left),
            right: Boolean(lights.direction_light_right),
            hazard: Boolean(lights.warning_lights),
            main: number(lights.main_light_stage),
            flash: Boolean(lights.flashing_lights),
            popups: Boolean(lights.are_headlights_visible),
            rain: Boolean(lights.rain_lights),
            wipers: number(lights.wiper_level),
            can: {
                popups: Boolean(can.are_headlights_visible),
                rain: Boolean(can.rain_lights),
                wipers: number(can.wiper_level) > 0,
                abs: has("abs_level"),
                stability: has("tc_level") || has("esc_level")
            },
            abs: Boolean(car.abs_active),
            absOff: has("abs_level") && number(aids.abs_level) === 0,
            slip: Boolean(car.tc_active) || car.esc_active === true,
            slipOff: (has("esc_level") && number(aids.esc_level) === 0) || (!has("esc_level") && has("tc_level") && number(aids.tc_level) === 0),
            handbrake: number(car.handbrake_percent),
            pedal: Math.max(number(car.clutch_percent), number(car.brake_percent)),
            share: number(car.fuel_liter_current_quantity_percent) || (electric ? number(car.kers_charge_perc) : 0),
            water: number(car.water_temperature_c),
            air: number(car.air_temperature_c),
            airKnown: typeof car.air_temperature_c === "number",
            oil: number(car.oil_pressure),
            volts: number(car.battery_voltage),
            pressure: pressures.length ? Math.min.apply(null, pressures) : 1,
            brake: Math.max.apply(null, tires(car, "brake_normalized_temperature")),
            body: Math.max(number(damage.damage_front), number(damage.damage_rear), number(damage.damage_left), number(damage.damage_right)),
            center: number(damage.damage_center),
            suspension: Math.max(number(damage.damage_suspension_lf), number(damage.damage_suspension_rf),
                number(damage.damage_suspension_lr), number(damage.damage_suspension_rr)),
            reverse: /^r/i.test(String(car.gear || "")),
            shift: Boolean(car.is_change_up_rpm),
            // EifelRP's cargo app marks a loaded car with the DRS switch, in cars that have no DRS
            loaded: Boolean(aids.is_drs_open) && !aidsSet.is_drs_open && !car.is_drs_available
        };
    };

    /** True once a number passed `on`, until it is back past `off`: no flickering at the limit. */
    const latched = function (memory, key, value, on, off) {
        const rising = on > off;

        if (rising ? value >= on : value <= on) { memory[key] = true; }

        if (rising ? value < off : value > off) { memory[key] = false; }

        return Boolean(memory[key]);
    };

    /** Something you set to carry in KS Car Sounds. */
    const carries = function () {
        return (ACEUIAppLoader.settings.specs("kscarsounds") || []).some(function (spec) {
            return spec.key.indexOf("load_") === 0 && spec.type === "toggle" && ACEUIAppLoader.settings.get("kscarsounds", spec.key) === true;
        });
    };

    // ---- the lights ----------------------------------------------------------------

    /**
     * One light each: key, group, name, color, whether it shows to begin with, what it means.
     *   says(now)    what it does; `now` is read() plus what think() worked out
     *   has(now)     false when this car has no such light
     *   check        comes on when you switch the ignition on
     *   key          works with the ignition off too
     *   other        its second color
     */
    const LIGHTS = [
        {
            name: "headlights", group: "lights", label: "Headlights", color: "green", on: true, key: true,
            hint: "The headlights are on. It blinks when you switch the car off and leave them on.",
            says: function (now) { return now.main > 0 ? (now.ignition ? ON : BLINK) : OFF; }
        },
        {
            name: "highbeam", group: "lights", label: "High beam", color: "blue", on: true, key: true,
            hint: "The high beams are on, or you flash them.",
            says: function (now) { return now.main > 1 || now.flash ? ON : OFF; }
        },
        {
            name: "popups", group: "lights", label: "Pop-ups", color: "green", on: true, key: true,
            hint: "The pop-up headlights are up. Only in cars that have them, for example the MX-5 NA.",
            has: function (now) { return now.can.popups; },
            says: function (now) { return now.popups ? ON : OFF; }
        },
        {
            name: "rainlight", group: "lights", label: "Rain light", color: "amber", on: true, key: true,
            hint: "The bright red light at the back for rain and fog. Mostly race cars have it.",
            has: function (now) { return now.can.rain; },
            says: function (now) { return now.rain ? ON : OFF; }
        },
        {
            name: "wipers", group: "lights", label: "Wipers", color: "green", on: true,
            hint: "The wipers are on.",
            has: function (now) { return now.can.wipers; },
            says: function (now) { return now.wipers > 0 ? ON : OFF; }
        },
        {
            name: "hazard", group: "lights", label: "Hazards", color: "red", on: false, key: true,
            hint: "The red triangle that blinks with the hazard lights. The two arrows blink as well.",
            says: function (now) { return now.hazard ? BLINK : OFF; }
        },
        {
            name: "parking", group: "warnings", label: "Parking brake", color: "red", on: true, check: true,
            hint: "The parking brake is on. It blinks when you drive off with it.",
            says: function (now) { return now.handbrake > 0.02 ? (now.kmh > 8 ? BLINK : ON) : OFF; }
        },
        {
            name: "belt", group: "warnings", label: "Seat belt", color: "red", on: true, check: true,
            hint: "Blinks for a few seconds when you get in and switch the ignition on, until you buckle up.",
            says: function (now) { return now.beltOpen ? BLINK : OFF; }
        },
        {
            name: "engine", group: "warnings", label: "Check engine", color: "amber", on: true, check: true,
            hint: "On until the engine runs. While driving: the engine took damage. Blinking means it's bad, so ease off.",
            says: function (now) {
                if (!now.running && !now.electric) { return ON; }

                return now.center > HIGH || now.body > HIGH ? BLINK : (now.center > MINOR ? ON : OFF);
            }
        },
        {
            name: "oil", group: "warnings", label: "Oil", color: "red", on: true, check: true,
            hint: "On until the engine runs, as in any car. While driving: the oil pressure is gone, so stop.",
            has: function (now) { return !now.electric; },
            says: function (now) { return !now.running || now.oilGone ? ON : OFF; }
        },
        {
            name: "battery", group: "warnings", label: "Battery", color: "red", on: true, check: true,
            hint: "The battery isn't being charged. On until the engine runs, or after it stalls.",
            says: function (now) { return (!now.running && !now.electric) || now.voltsGone ? ON : OFF; }
        },
        {
            name: "temperature", group: "warnings", label: "Temperature", color: "red", other: "blue", on: true, check: true,
            hint: "Blue: the engine is still cold, so go easy on it. Red: it's too hot, over 212 F.",
            has: function (now) { return !now.electric; },
            says: function (now) { return now.hot ? ON : (now.cold && now.running ? OTHER : OFF); }
        },
        {
            name: "fuel", group: "warnings", label: "Low fuel", color: "amber", on: true, check: true,
            hint: "Less than an eighth of a tank left. It blinks on the last drops.",
            says: function (now) { return now.share > 0 && now.low ? (now.share < LAST_FUEL ? BLINK : ON) : OFF; }
        },
        {
            name: "tires", group: "warnings", label: "Tire pressure", color: "amber", on: true, check: true,
            hint: "A tire has far too little air. Cold tires can set it off too, until they warm up.",
            says: function (now) { return now.flat ? ON : OFF; }
        },
        {
            name: "brakes", group: "warnings", label: "Brakes", color: "amber", on: true, check: true,
            hint: "The brakes are too hot and can fade. Try it: brake hard again and again down a hill.",
            says: function (now) { return now.brakesHot ? ON : OFF; }
        },
        {
            name: "service", group: "warnings", label: "Service", color: "amber", on: false, check: true,
            hint: "Something is bent: the body or the suspension took damage. Time for the workshop.",
            says: function (now) { return now.suspension > MINOR || now.body > MINOR ? ON : OFF; }
        },
        {
            name: "airbag", group: "warnings", label: "Airbag", color: "red", on: false, check: true,
            hint: "Stays on after a hard crash, as if the airbags went off.",
            says: function (now) { return now.body > HIGH ? ON : OFF; }
        },
        {
            name: "abs", group: "driving", label: "ABS", color: "amber", on: true, check: true,
            hint: "Flickers while ABS keeps the wheels from locking. Stays on when you switched ABS off.",
            has: function (now) { return now.can.abs; },
            says: function (now) { return now.absWorks ? FLICKER : (now.absOff ? ON : OFF); }
        },
        {
            name: "stability", group: "driving", label: "Stability", color: "amber", on: true, check: true,
            hint: "Flickers while traction or stability control catches a slide. Stays on when you switched it off.",
            has: function (now) { return now.can.stability; },
            says: function (now) { return now.slipWorks ? FLICKER : (now.slipOff ? ON : OFF); }
        },
        {
            name: "reverse", group: "driving", label: "Reverse", color: "white", on: true,
            hint: "You are in reverse.",
            says: function (now) { return now.reverse ? ON : OFF; }
        },
        {
            name: "ice", group: "driving", label: "Icy road", color: "blue", on: true,
            hint: "It's 39 F or colder outside, so the road can be slippery.",
            says: function (now) { return now.icy ? ON : OFF; }
        },
        {
            name: "speed", group: "driving", label: "65 mph", color: "amber", on: false,
            hint: "The light that went with the speed chime in old Japanese cars. You pick the speed on the Look page.",
            says: function (now) { return now.fast ? ON : OFF; }
        },
        {
            name: "shift", group: "driving", label: "Shift up", color: "green", on: false,
            hint: "Time for the next gear.",
            has: function (now) { return !now.electric; },
            says: function (now) { return now.shift && now.running ? ON : OFF; }
        },
        {
            name: "pedal", group: "driving", label: "Press pedal", color: "green", on: false,
            hint: "Ignition on, engine off: press the clutch or the brake to start. It goes out when you do.",
            has: function (now) { return !now.electric; },
            says: function (now) { return !now.running && now.pedal < 0.5 ? ON : OFF; }
        },
        {
            name: "pump", group: "extra", label: "Fuel pump", color: "amber", on: true,
            hint: "The fuel pump builds up pressure after you switch the ignition on. Start the engine when it goes out.",
            has: function (now) { return !now.electric; },
            says: function (now) { return now.priming ? ON : OFF; }
        },
        {
            name: "fan", group: "extra", label: "Cooling down", color: "amber", on: true, key: true,
            hint: "You switched off a hot engine. On while it ticks and cools, which takes a few minutes after a hard drive.",
            has: function (now) { return !now.electric; },
            says: function (now) { return now.coolingDown ? ON : OFF; }
        },
        {
            name: "cargo", group: "extra", label: "Cargo", color: "white", on: true, key: true,
            hint: "You carry something: picked on the Cargo page of KS Car Sounds, or loaded in an EifelRP job.",
            says: function (now) { return now.loaded || now.carries ? ON : OFF; }
        }
    ];

    const ARROWS = [
        { name: "left", color: "green", key: true, says: function (now) { return now.left || now.hazard ? BLINK : OFF; } },
        { name: "right", color: "green", key: true, says: function (now) { return now.right || now.hazard ? BLINK : OFF; } }
    ];

    const GROUPS = [["lights", "Lights"], ["warnings", "Warnings"], ["driving", "Driving"], ["extra", "From KS Car Sounds"]];

    // ---- settings ------------------------------------------------------------------

    const onPage = function (page) { return function () { return get("page") === page; }; };

    const size = me.scaleSpec({ label: "Size", value: 1, min: 0.5, max: 3, step: 0.1 });

    size.hint = "How big the lights are. 1 is about as big as on a real dashboard, 2 is twice that.";

    const chips = GROUPS.reduce(function (list, group) {
        const first = group[0] === "lights" ? [{
            key: SHOW_KEY + "arrows", type: "toggle", label: "Turn signals", value: true,
            hint: "The two green arrows, one at each end. Both blink with the hazard lights."
        }] : [];

        return list.concat([{ key: "group_" + group[0], type: "section", label: group[1], flow: "chips", when: onPage("lights") }], first,
            LIGHTS.filter(function (light) { return light.group === group[0]; }).map(function (light) {
                return { key: SHOW_KEY + light.name, type: "toggle", label: light.label, value: light.on, hint: light.hint };
            }));
    }, []);

    const wanted = { test: null, forget: null };      // set by attach: the buttons below need the lights

    /** What each car keeps for itself: where the lights are and every setting, but the keys and the switch for this itself. */
    const SHARED_KEYS = ["page", "toggleKey", "per_car"];
    const perCarKeys = function () {
        return (ACEUIAppLoader.settings.specs(NAME) || []).filter(function (spec) {
            return ["toggle", "range", "choice"].indexOf(spec.type) >= 0 && SHARED_KEYS.indexOf(spec.key) < 0;
        }).map(function (spec) { return spec.key; });
    };

    ACEUIAppLoader.settings.define(NAME, [
        {
            key: "page", type: "choice", label: "Show", value: "lights", options: ["lights", "look"], segmented: true,
            labels: { lights: "Which lights", look: "Look" },
            hint: "Which lights: switch each one on or off. Look: size, shape, colors and brightness."
        },
        {
            key: "test", type: "action", label: "Try them out", button: "Light them up",
            hint: "Lights up everything you switched on, so you can place and size it.",
            press: function () { if (wanted.test) { wanted.test(); } }
        }
    ].concat(chips, [
        { key: "look_shape", type: "section", label: "Shape", when: onPage("look") },
        {
            key: "shape", type: "choice", label: "Shape", value: "line", options: ["line", "two", "arc", "column"], segmented: true,
            labels: { line: "One line", two: "Two lines", arc: "Arc", column: "Column" },
            hint: "Arc bends the line like the top of a gauge. Column suits the edge of the screen."
        },
        size,
        {
            key: "fit", type: "toggle", label: "Only lights this car has", value: true,
            hint: "Leaves out what the car can't do. For example, no ABS light in an AE86."
        },
        { key: "look_light", type: "section", label: "Light", when: onPage("look") },
        {
            key: "colors", type: "choice", label: "Colors", value: "real", options: ["real", "amber", "white"], segmented: true,
            labels: { real: "Real", amber: "Amber", white: "White" },
            hint: "Real: red, amber, green and blue, as in a car. Amber or white: one color for all of them."
        },
        {
            key: "bright", type: "range", label: "Brightness", value: 90, min: 20, max: 100, step: 5, unit: "%", digits: 0,
            hint: "How bright a light is when it's on. Try 60 at night."
        },
        {
            key: "glow", type: "range", label: "Glow", value: 40, min: 0, max: 100, step: 10, unit: "%", digits: 0,
            hint: "The soft shine around a light. 0 is flat and clean."
        },
        {
            key: "unlit", type: "range", label: "Unlit icons", value: 10, min: 0, max: 50, step: 5, unit: "%", digits: 0,
            hint: "How much you see of a light that's off. 0 hides it until it comes on."
        },
        {
            key: "dark", type: "range", label: "Background", value: 0, min: 0, max: 100, step: 5, unit: "%", digits: 0,
            hint: "A dark strip behind the lights. Helps on a bright road. 0 is none."
        },
        { key: "look_car", type: "section", label: "Each car", when: onPage("look") },
        {
            key: "per_car", type: "toggle", label: "Each car its own", value: true,
            hint: "Each car keeps where you put the lights, which ones show, their look and the speed light. A car you haven't changed yet takes the last car's."
        },
        {
            key: "forget", type: "action", label: "This car", button: "Use the shared layout",
            when: function () { return get("page") === "look" && get("per_car") !== false; },
            hint: "Forgets this car's own layout. It keeps what you see now until you change something, like a new car.",
            press: function () { if (wanted.forget) { wanted.forget(); } }
        },
        { key: "look_more", type: "section", label: "More", when: onPage("look") },
        {
            key: "check", type: "toggle", label: "Light check", value: true,
            hint: "Every warning light comes on for two seconds when you switch the ignition on, as in a real car."
        },
        {
            key: "limit", type: "range", label: "Speed light at", value: 65, min: 25, max: 200, step: 5, unit: "mph", digits: 0,
            hint: "The speed where the 65 mph light comes on, if you use it. For example 75 for the highway."
        },
        {
            key: "toggleKey", type: "key", label: "Show or hide", value: "",
            hint: "A key that shows and hides the lights. Click, then press a free key, for example F6."
        }
    ]), { width: "30rem", hints: "footer" });

    // ---- placing them --------------------------------------------------------------

    const CELL = 1.9;       // em, one light
    const GAP = 0.35;       // between the arrows and the rest
    const PAD = 0.15;

    /** Where each of `count` lights goes, in em: [[x, y], ...], and the two arrows. */
    const places = function (shape, count, arrows) {
        const side = arrows ? CELL + GAP : 0;
        const spots = [];
        let width = 0;
        let height = CELL;

        if (shape === "column") {
            const top = arrows ? CELL + GAP : 0;

            width = arrows ? CELL * 2 : CELL;
            height = top + count * CELL;

            for (let i = 0; i < count; i += 1) { spots.push([(width - CELL) / 2, top + i * CELL]); }

            return { spots: spots, left: [0, 0], right: [CELL, 0], width: width, height: height };
        }

        if (shape === "two") {
            const first = Math.ceil(count / 2);
            const second = count - first;

            width = side * 2 + first * CELL;
            height = second ? CELL * 2 : CELL;

            for (let i = 0; i < first; i += 1) { spots.push([side + i * CELL, 0]); }

            for (let i = 0; i < second; i += 1) { spots.push([side + (first - second) * CELL / 2 + i * CELL, CELL]); }

            return { spots: spots, left: [0, (height - CELL) / 2], right: [width - CELL, (height - CELL) / 2], width: width, height: height };
        }

        width = side * 2 + count * CELL;

        const bend = shape === "arc" ? Math.min(3.5, width * 0.09) : 0;
        const drop = function (x) {
            const across = width > CELL ? x / (width - CELL) * 2 - 1 : 0;

            return bend * across * across;
        };

        height = CELL + bend;

        for (let i = 0; i < count; i += 1) { spots.push([side + i * CELL, drop(side + i * CELL)]); }

        return { spots: spots, left: [0, drop(0)], right: [width - CELL, drop(width - CELL)], width: width, height: height };
    };

    const div = function (parent, name) {
        const node = ACEUIAppLoader.dom.div({});

        node.className = name;
        parent.appendChild(node);

        return node;
    };

    const build = function (parent, light, spot) {
        const one = get("colors");
        const shade = function (color) { return one === "real" ? color : one; };
        const node = div(parent, "kd-light");
        const unlit = div(node, "kd-unlit");
        const colors = light.other ? [light.color, light.other] : [light.color];

        node.style.left = (spot[0] + PAD).toFixed(2) + "em";
        node.style.top = (spot[1] + PAD).toFixed(2) + "em";
        unlit.innerHTML = icons.svg(light.name, "#ffffff");
        unlit.style.opacity = String(get("unlit") / 100);

        return {
            light: light, node: node, state: OFF, shown: "", until: 0, from: 0,
            faces: colors.map(function (color) {
                const glow = div(node, "kd-glow");
                const lit = div(node, "kd-lit");

                glow.style.backgroundImage = "radial-gradient(circle, rgba(" + GLOWS[shade(color)] + ", " + (get("glow") / 200).toFixed(2)
                    + ") 0%, rgba(" + GLOWS[shade(color)] + ", 0) 68%)";
                lit.innerHTML = icons.svg(light.name, COLORS[shade(color)], true);

                return [glow, lit];
            })
        };
    };

    /** Which lights this car has, as text: when that changes the row is drawn again. */
    const layoutOf = function (state) {
        return state.now ? LIGHTS.map(function (light) { return !light.has || light.has(state.now) ? "1" : "0"; }).join("") : "";
    };

    /** Draw the row again: after a change in the settings, or in a car with other lights. */
    const arrange = function (state) {
        const fit = get("fit");
        const now = state.now;
        const shown = LIGHTS.filter(function (light) {
            return get(SHOW_KEY + light.name) && (!fit || !now || !light.has || light.has(now));
        });
        const arrows = get(SHOW_KEY + "arrows");
        const plan = places(get("shape"), shown.length, arrows);

        ACEUIAppLoader.dom.clear(state.box);
        state.bulbs = shown.map(function (light, index) { return build(state.box, light, plan.spots[index]); });

        if (arrows) {
            state.bulbs.unshift(build(state.box, ARROWS[0], plan.left));
            state.bulbs.push(build(state.box, ARROWS[1], plan.right));
        }

        state.box.style.opacity = String(get("bright") / 100);
        state.back.style.opacity = String(get("dark") / 100);
        state.root.style.width = (plan.width + PAD * 2).toFixed(2) + "em";
        state.root.style.height = (plan.height + PAD * 2).toFixed(2) + "em";
        state.layout = layoutOf(state);
    };

    // ---- working out what is on ----------------------------------------------------

    const sweep = function (state, at, everything) {
        state.bulbs.filter(function (bulb) { return everything || bulb.light.check; }).forEach(function (bulb, index) {
            bulb.from = at + index * CHECK_STEP_MS;
            bulb.until = bulb.from + CHECK_FOR_MS;
        });
    };

    const warm = function (state, now, seconds) {
        const power = Math.min(1, Math.max(0, now.gas)) * Math.min(1, now.revs);
        const aim = now.running ? Math.min(1, HEAT.idle + HEAT.per_power * power) : 0;
        const slow = !now.running ? HEAT.off : (aim > state.heat ? HEAT.warming : HEAT.cooling);

        state.heat += (aim - state.heat) * (1 - Math.exp(-seconds / slow));
    };

    /** Adds what takes memory: how long something lasts, what came before. */
    const think = function (state, now, at) {
        const memory = state.memory;
        const gettingIn = now.ignition && !state.ignition;

        if (gettingIn) {
            if (get("check")) { sweep(state, at, false); }

            state.keyAt = at;

            if (now.kmh < 5 && (!state.belted || at - state.offAt > NEW_TRIP_MS)) { state.beltUntil = at + BELT_FOR_MS; }

            state.belted = true;
        }

        if (!now.ignition && state.ignition) { state.offAt = at; }

        state.ignition = now.ignition;

        if (now.abs) { state.absAt = at; }

        if (now.slip) { state.slipAt = at; }

        // a car that never shows oil pressure or a voltage doesn't have the gauge: nothing to warn about
        if (now.running && now.oil > 0.8) { memory.oilSeen = true; }

        if (now.running && now.volts > 11.5) { memory.voltsSeen = true; }

        now.beltOpen = at < state.beltUntil && now.kmh < 25;
        now.priming = now.ignition && !now.running && at - state.keyAt < PUMP_FOR_MS;
        now.coolingDown = !now.running && state.heat >= HEAT.shows;
        now.absWorks = at - state.absAt < FLICKER_FOR_MS && now.kmh > 3;
        now.slipWorks = at - state.slipAt < FLICKER_FOR_MS && now.kmh > 1;
        now.oilGone = Boolean(memory.oilSeen) && now.oil < 0.3;
        now.voltsGone = Boolean(memory.voltsSeen) && now.volts < 11;
        now.hot = latched(memory, "hot", now.water, HOT_C, HOT_C - 4);
        now.cold = latched(memory, "cold", now.water, COLD_C, COLD_C + 4);
        now.low = latched(memory, "low", now.share, LOW_FUEL, LOW_FUEL + 0.03);
        now.flat = latched(memory, "flat", now.pressure, 0.72, 0.8);
        now.brakesHot = latched(memory, "brakesHot", now.brake, 1.6, 1.35);
        now.icy = now.airKnown && latched(memory, "icy", now.air, ICY_C, ICY_C + 1);
        now.fast = latched(memory, "fast", now.kmh, get("limit") * KMH_PER_MPH, (get("limit") - 3) * KMH_PER_MPH);
        now.carries = state.carries;
    };

    const show = function (state, at) {
        const now = state.now;

        state.bulbs.forEach(function (bulb) {
            const light = bulb.light;
            const withArrows = !light.group || light.name === "hazard";
            let says = now && (now.ignition || light.key) ? light.says(now) : OFF;

            if (at >= bulb.from && at < bulb.until) { says = ON; }

            const lit = says === ON || says === OTHER
                || (says === BLINK && (withArrows ? at - state.blinkAt : at) % BLINK_MS < BLINK_MS / 2)
                || (says === FLICKER && at % FLICKER_MS < FLICKER_MS / 2);
            const face = lit ? (says === OTHER ? "1" : "0") : "";

            if (face === bulb.shown) { return; }

            bulb.shown = face;
            bulb.faces.forEach(function (parts, index) {
                parts.forEach(function (part) { ACEUIAppLoader.dom.setClass(part, "kd-on", face === String(index)); });
            });
        });
    };

    // ---- the loop ------------------------------------------------------------------

    const save = function (state, at) {
        state.saved = at;
        me.remember("was", { at: at, ignition: state.ignition, belted: state.belted, offAt: state.offAt, heat: Number(state.heat.toFixed(3)) });
    };

    /** After Escape and resume this page starts again: don't greet you as if you just got in. */
    const restore = function (state, at) {
        const was = me.recall("was", null);

        if (!was || typeof was.at !== "number" || at - was.at > AWAY_MS || at < was.at) { return; }

        state.ignition = Boolean(was.ignition);
        state.belted = Boolean(was.belted);
        state.offAt = Number(was.offAt) || 0;
        state.heat = (Number(was.heat) || 0) * (was.ignition ? 1 : Math.exp(-(at - was.at) / 1000 / HEAT.off));
    };

    /** A line in the log now and then: what the limits above have to be checked against. */
    const report = function (state, at) {
        const now = state.now;

        state.reported = at;
        me.log("water " + now.water + ", oil " + now.oil.toFixed(2) + ", volts " + now.volts.toFixed(1) + ", tire " + now.pressure.toFixed(2)
            + ", brake " + now.brake.toFixed(2) + ", damage " + now.body.toFixed(2) + "/" + now.center.toFixed(2) + "/" + now.suspension.toFixed(2)
            + ", fuel " + now.share.toFixed(2) + ", air " + now.air + ", heat " + state.heat.toFixed(2) + ", lights " + state.layout);
    };

    const tick = function (state) {
        const at = Date.now();

        if (at - state.sampled < SAMPLE_MS) { return; }

        const seconds = Math.min(0.5, (at - state.sampled) / 1000);

        state.sampled = at;

        const car = window.ModelCurrentCar;
        const mine = Boolean(car && car.has_focused_car && car.is_player_car !== false && car.low_frequency);

        ACEUIAppLoader.dom.setClass(state.root, "kd-no-car", !mine);

        if (!mine) { return; }

        const now = read(car);

        if (state.percar) { state.percar.tick(car, at); }

        warm(state, now, seconds);

        if (at - state.looked > 1000) { state.looked = at; state.carries = carries(); }

        if (!(now.left || now.right || now.hazard) || !state.signaled) { state.blinkAt = at; }

        state.signaled = now.left || now.right || now.hazard;
        state.now = now;

        if (get("fit") && layoutOf(state) !== state.layout) { arrange(state); }

        think(state, now, at);

        if (!ACEUIAppLoader.hudHidden()) { show(state, at); }

        if (at - state.saved > SAVE_MS) { save(state, at); }

        if (at - state.reported > REPORT_MS && now.ignition) { report(state, at); }
    };

    const attach = function (root) {
        const at = Date.now();
        const state = {
            root: root, box: null, back: null, bulbs: [], layout: "", now: null, memory: {},
            sampled: 0, looked: 0, saved: at, reported: at - REPORT_MS + 15000,
            ignition: false, belted: false, offAt: 0, keyAt: 0, beltUntil: 0, absAt: 0, slipAt: 0, blinkAt: 0, signaled: false,
            heat: 0, carries: false
        };

        root.innerHTML = "";
        root.classList.add("ks-dash");
        state.back = div(root, "kd-back");
        state.box = div(root, "kd-lights");
        restore(state, at);
        arrange(state);
        state.ui = me.panel(root, function () { tick(state); }, {
            onSaved: function (pos) { if (state.percar) { state.percar.moved(pos); } }
        });
        state.scale = me.scale(root, { min: 0.5, max: 3, step: 0.1 });
        state.percar = percar ? percar.make({ me: me, name: NAME, keys: perCarKeys(), root: root, panel: function () { return state.ui; } }) : null;
        state.off = ACEUIAppLoader.settings.onChange(NAME, function (key, value) {
            if (state.percar) { state.percar.changed(key); }

            if (key === "per_car") { return; }

            if (key === "page" || key === "scale" || key === "check" || key === "limit" || key === "toggleKey") { return; }

            arrange(state);

            if (key.indexOf(SHOW_KEY) !== 0) { return; }

            if (value && Date.now() - at > 3000) {
                state.bulbs.forEach(function (bulb) {
                    const its = bulb.light.group ? bulb.light.name : "arrows";

                    if (its === key.slice(SHOW_KEY.length)) { bulb.from = Date.now(); bulb.until = bulb.from + SHOWN_FOR_MS; }
                });
            }
        });
        wanted.test = function () { sweep(state, Date.now(), true); };
        wanted.forget = function () { if (state.percar && state.percar.forget()) { me.log("this car uses the shared layout again"); } };

        return state;
    };

    const detach = function (state) {
        wanted.test = null;
        wanted.forget = null;

        if (state.percar) { state.percar.stop(); }

        if (typeof state.off === "function") { state.off(); }

        state.scale.stop();
        state.ui.stop();
        save(state, Date.now());
    };

    me.mount(attach, detach);
    me.toggle(function () { return get("toggleKey"); });
}());
