/*
 * KS Trip Computer -- the gauges: the same numbers as the window, drawn like an instrument cluster.
 *
 * A dial for the fuel economy right now, with a mark for the average. On its left the fuel and how far
 * it takes you, on its right a rolling odometer and how you did over the last miles. Or the same as a
 * plain row of icons. The trip itself is worked out in kstripcomputer.js; this only draws it.
 *
 * Nothing here is redrawn: segments and icons switch between lit and unlit, digits and the mark move.
 */
(function () {
    const SEGMENTS = 41;            // of the dial
    const FROM_DEG = -120;
    const TO_DEG = 120;
    const FUEL_PARTS = 12;
    const BARS = 12;                // of the last miles
    const DIGITS = 4;               // of the trip odometer, the last one is tenths
    const CAR_DIGITS = 6;           // of the car's: up to 99,999.9
    const DIGIT_EM = 1.3;           // how high one is, see the stylesheet

    const DRAW_MS = 100;
    const TEXT_MS = 500;
    const EASE = 0.3;               // how far the dial moves towards the new value each time it's drawn
    const SWEEP_MS = 1500;

    const POOR = 0.25;              // of the dial: red below the first, amber below the second
    const FAIR = 0.45;
    const LOW_FUEL = 0.12;

    const COLORS = { green: "#2fd673", amber: "#ffac1c", red: "#ff4034", white: "#f4f4f4" };
    const SHADES = { green: "47, 214, 115", amber: "255, 172, 28", red: "255, 64, 52", white: "244, 244, 244" };

    const ICONS = {
        fuel: "M4 20.5 V5 C4 3.8 4.8 3.2 5.8 3.2 H11.6 C12.6 3.2 13.4 3.8 13.4 5 V20.5 M2.6 20.5 H14.8 M6.4 9.6 H11 M13.4 12 H15 C16.2 12 16.6 12.8 16.6 13.8 V16.6 C16.6 18.8 20.4 18.8 20.4 16.6 V9 L17 5.4",
        charge: "M13 2.6 L5 13.4 H11.4 L10.4 21.4 L19 10 H12.4 Z",
        leaf: "M4.4 19.6 C3 9.6 10 4 20.4 4.2 C20.8 14.6 14.4 20.6 6.6 17.6 M3.2 21.6 C5.6 15.6 9.6 11.8 14.6 9.6",
        road: "M8.4 3.2 L3 20.8 M15.6 3.2 L21 20.8 M12 3.6 V6.6 M12 10.2 V13.6 M12 17.2 V20.6",
        clock: "M2.8 12 A9.2 9.2 0 1 1 21.2 12 A9.2 9.2 0 1 1 2.8 12 Z M12 6.4 V12 L15.8 14.4"
    };

    const svg = function (name, color) {
        const path = function (shade, width) {
            return "<path d=\"" + ICONS[name] + "\" fill=\"none\" stroke=\"" + shade + "\" stroke-width=\"" + width
                + "\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/>";
        };

        return "<svg viewBox=\"0 0 24 24\"><g opacity=\"0.35\">" + path("#000000", 3.2) + "</g>" + path(color, 1.7) + "</svg>";
    };

    const div = function (parent, name, text) {
        const node = ACEUIAppLoader.dom.div({}, text);

        node.className = name;
        parent.appendChild(node);

        return node;
    };

    const colorOf = function (share) { return share < POOR ? "red" : (share < FAIR ? "amber" : "green"); };

    /** `get` reads a setting. Returns the handle the trip computer works with. */
    const create = function (root, get) {
        const state = { box: null, back: null, parts: null, dial: 0, drawn: 0, texts: 0, sweepAt: -SWEEP_MS, shown: {} };

        const shade = function (color) { return get("colors") === "real" ? color : get("colors"); };

        /** Something that is lit or not. The unlit one stays faintly visible. */
        const lamp = function (parent, name, color) {
            const node = div(parent, name);
            const lit = div(node, name + "-lit");

            node.style.backgroundColor = "rgba(255, 255, 255, " + (get("unlit") / 100).toFixed(2) + ")";
            lit.style.backgroundColor = COLORS[shade(color)];

            if (get("glow") > 0) { lit.style.boxShadow = "0 0 0.45em rgba(" + SHADES[shade(color)] + ", " + (get("glow") / 100).toFixed(2) + ")"; }

            return { node: node, lit: lit, on: false };
        };

        const light = function (one, on) {
            if (one.on === on) { return; }

            one.on = on;
            one.lit.style.opacity = on ? "1" : "0";
        };

        /** An icon in each of its colors, one on top of the other; `pick` shows one. */
        const icon = function (parent, name, colors) {
            const node = div(parent, "kg-icon");

            return {
                node: node,
                at: -1,
                faces: colors.map(function (color) {
                    const face = div(node, "kg-face");

                    face.innerHTML = svg(name, color === "unlit" ? "rgba(255, 255, 255, " + Math.max(0.12, get("unlit") / 100).toFixed(2) + ")" : COLORS[shade(color)]);

                    return face;
                })
            };
        };

        const pick = function (one, at) {
            if (one.at === at) { return; }

            one.at = at;
            one.faces.forEach(function (face, index) { face.style.opacity = index === at ? "1" : "0"; });
        };

        const text = function (node, value) {
            if (node && node.textContent !== value) { node.textContent = value; }
        };

        // ---- building ----------------------------------------------------------------

        const digits = function () { return get("odometer") === "car" ? CAR_DIGITS : DIGITS; };

        const odometer = function (parent) {
            const box = div(parent, "kg-odometer");
            const rolls = [];
            const count = digits();

            for (let i = 0; i < count; i += 1) {
                const window = div(box, i === count - 1 ? "kg-digit kg-tenths" : "kg-digit");
                const strip = div(window, "kg-strip");

                // 0 twice, so nine can roll on to it
                for (let n = 0; n <= 10; n += 1) { div(strip, "kg-number", String(n % 10)); }

                rolls.push({ strip: strip, at: -1 });
            }

            return rolls;
        };

        const buildDial = function (box) {
            const parts = { ticks: [], fuel: [], bars: [] };
            const left = div(box, "kg-side kg-left");
            const dial = div(box, "kg-dial");
            const right = div(box, "kg-side kg-right");

            // the dial
            for (let i = 0; i < SEGMENTS; i += 1) {
                const share = i / (SEGMENTS - 1);
                const tick = lamp(dial, "kg-tick", colorOf(share));

                tick.node.style.transform = "rotate(" + (FROM_DEG + (TO_DEG - FROM_DEG) * share).toFixed(1) + "deg) translateY(-3.35em)";
                parts.ticks.push(tick);
            }

            parts.mark = div(dial, "kg-mark");
            parts.mark.style.backgroundColor = COLORS.white;

            const middle = div(dial, "kg-middle");

            parts.now = div(middle, "kg-now", "--");
            parts.nowUnit = div(middle, "kg-unit");
            parts.average = div(middle, "kg-average");
            parts.leaf = icon(div(dial, "kg-leaf"), "leaf", ["unlit", "green"]);

            // the fuel
            const range = div(left, "kg-line");

            parts.pump = icon(range, "fuel", ["white", "amber", "red"]);
            parts.charge = icon(range, "charge", ["white", "amber", "red"]);
            parts.charge.node.classList.add("kg-over");
            parts.range = div(range, "kg-big", "--");
            parts.rangeUnit = div(range, "kg-unit");

            const tank = div(left, "kg-parts");

            for (let i = 0; i < FUEL_PARTS; i += 1) {
                const share = (i + 0.5) / FUEL_PARTS;

                parts.fuel.push(lamp(tank, "kg-part", share < LOW_FUEL ? "red" : (share < LOW_FUEL * 2 ? "amber" : "white")));
            }

            parts.left = div(left, "kg-small");

            // the trip
            const road = div(right, "kg-line");

            parts.rolls = odometer(road);
            parts.distanceUnit = div(road, "kg-unit");

            const bars = div(right, "kg-parts kg-bars");

            for (let i = 0; i < BARS; i += 1) {
                const slot = div(bars, "kg-slot");

                slot.style.backgroundColor = "rgba(255, 255, 255, " + (get("unlit") / 200).toFixed(2) + ")";
                parts.bars.push({ bar: div(slot, "kg-bar"), said: "" });
            }

            parts.time = div(right, "kg-small");

            return parts;
        };

        const buildRow = function (box) {
            const parts = { items: {} };

            [["range", "fuel", ["white", "amber", "red"]], ["now", "leaf", ["white", "green"]], ["distance", "road", ["white"]], ["time", "clock", ["white"]]]
                .forEach(function (item) {
                    if (!get("show_" + item[0])) { return; }

                    const node = div(box, "kg-item");

                    parts.items[item[0]] = { icon: icon(node, item[1], item[2]), value: div(node, "kg-big", "--"), unit: div(node, "kg-unit") };
                });

            return parts;
        };

        const build = function () {
            const row = get("gauge") === "row";

            root.innerHTML = "";
            root.className = root.className.split(" ").filter(function (name) { return name.indexOf("kg-") !== 0; }).join(" ");
            root.classList.add("ks-gauges", row ? "kg-as-row" : "kg-as-dial");
            root.style.fontSize = get("gaugeSize") + "rem";
            state.back = div(root, "kg-back");
            state.back.style.opacity = String(get("gaugeDark") / 100);
            state.box = div(root, "kg-box");
            state.box.style.opacity = String(get("bright") / 100);
            state.row = row;
            state.parts = row ? buildRow(state.box) : buildDial(state.box);
            state.shown = {};
            state.texts = 0;
            state.drawn = 0;
        };

        // ---- drawing -----------------------------------------------------------------

        /** The digits roll like the real thing: the tenths all the time, the others as the one before passes nine. */
        const roll = function (value) {
            const count = state.parts.rolls.length;

            const tenths = Math.max(0, value) * 10;

            for (let i = count - 1; i >= 0; i -= 1) {
                const below = Math.pow(10, count - 1 - i);
                const digit = Math.floor(tenths / below) % 10;
                // the tenths turn all the time; a digit moves along only while every one below it turns from 9 to 0
                const at = digit + Math.max(0, (tenths % below) - (below - 1));
                const one = state.parts.rolls[i];
                const text = (-at * DIGIT_EM).toFixed(2);

                if (one.at !== text) {
                    one.at = text;
                    one.strip.style.transform = "translateY(" + text + "em)";
                }
            }
        };

        const alarm = function (said) { return said.reach === "empty" ? 2 : (said.reach === "low" ? 1 : 0); };

        const drawDial = function (said, at, texts) {
            const parts = state.parts;
            const gone = at - state.sweepAt;
            const sweeping = gone >= 0 && gone < SWEEP_MS;
            // up, and back down to where the needle belongs
            const wave = sweeping ? Math.sin(Math.PI * gone / SWEEP_MS) : 0;

            state.dial += (said.now - state.dial) * EASE;

            const dial = Math.max(wave, Math.min(1, state.dial));

            parts.ticks.forEach(function (tick, index) { light(tick, dial > 0 && index / (SEGMENTS - 1) <= dial); });

            const share = Math.max(wave, said.share);

            parts.fuel.forEach(function (one, index) { light(one, share > (index + 0.25) / FUEL_PARTS); });

            parts.bars.forEach(function (one, index) {
                const value = said.history[said.history.length - BARS + index];
                const height = Math.max(wave * (index + 1) / BARS, value === undefined ? 0 : Math.max(0.08, Math.min(1, value)));
                const key = height.toFixed(2);

                if (one.said === key) { return; }

                one.said = key;
                one.bar.style.transform = "scaleY(" + key + ")";
                one.bar.style.backgroundColor = COLORS[shade(colorOf(height))];
            });

            roll(said.distance);

            if (!texts) { return; }

            parts.mark.style.opacity = said.average === null ? "0" : "0.9";

            if (said.average !== null) {
                parts.mark.style.transform = "rotate(" + (FROM_DEG + (TO_DEG - FROM_DEG) * Math.min(1, said.average)).toFixed(1) + "deg) translateY(-4.05em)";
            }

            text(parts.now, said.text.now[0]);
            text(parts.nowUnit, said.text.now[1]);
            text(parts.average, "avg " + said.text.average[0]);
            text(parts.range, said.text.range[0]);
            text(parts.rangeUnit, said.text.range[1]);
            text(parts.left, said.text.left.join(" "));
            text(parts.distanceUnit, said.text.distance[1]);
            text(parts.time, said.text.time.join(" ") + "\u00a0\u00a0\u00a0" + said.text.speed.join(" "));
            pick(parts.leaf, said.eco ? 1 : 0);
            pick(said.electric ? parts.charge : parts.pump, alarm(said));
            pick(said.electric ? parts.pump : parts.charge, -1);
        };

        const drawRow = function (said) {
            const items = state.parts.items;

            Object.keys(items).forEach(function (name) {
                text(items[name].value, said.text[name][0]);
                text(items[name].unit, said.text[name][1]);
                pick(items[name].icon, name === "range" ? alarm(said) : (name === "now" && said.eco ? 1 : 0));
            });
        };

        build();

        return {
            root: root,
            build: build,
            sweep: function (at) { state.sweepAt = at; },
            /** Every frame; `tell` gives the numbers when something is drawn. */
            frame: function (at, tell) {
                const sweeping = at - state.sweepAt < SWEEP_MS;

                if (!sweeping && at - state.drawn < DRAW_MS) { return; }

                const texts = at - state.texts >= TEXT_MS;

                state.drawn = at;

                if (texts) { state.texts = at; }

                if (!state.row) { drawDial(tell(), at, texts); } else if (texts) { drawRow(tell()); }
            }
        };
    };

    ACEUIAppLoader.shared.register("kstripcomputer.gauges", { create: create });
}());
