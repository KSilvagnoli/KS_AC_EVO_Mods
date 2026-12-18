/*
 * KS Sky -- what the window is made of: colors, icons, lamps that are lit or not, and the way of the sun.
 */
(function () {
    const DAY_MIN = 1440;
    const DAWN_MIN = 375;               // where the little sun rises and sets: a day in August
    const DUSK_MIN = 1245;
    const COLORS = { amber: "#ffac1c", white: "#f4f4f4" };

    const CLOUD = "M7 14h10a3.7 3.7 0 0 0 .6-7.35A5.7 5.7 0 0 0 6.5 6.3A3.9 3.9 0 0 0 7 14z";
    const ICONS = {
        clear: "M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8",
        clouds: "M9 5.2V3M4.3 7.1L2.8 5.6M13.7 7.1l1.5-1.5M5.2 12.2A4 4 0 1 1 12.6 9.2M9 20h8.5a3.3 3.3 0 0 0 .4-6.57A5 5 0 0 0 8.4 13.2A3.5 3.5 0 0 0 9 20z",
        overcast: "M6 19h9a3.6 3.6 0 0 0 .5-7.16A5.3 5.3 0 0 0 5.3 11.6A3.8 3.8 0 0 0 6 19zM9 7.2A4.6 4.6 0 0 1 17.6 8.4A3.2 3.2 0 0 1 19.4 14.3",
        drizzle: CLOUD + "M9 17.5v1M15 17.5v1M12 20v1",
        rain: CLOUD + "M8.5 17l-1 3.5M12.5 17l-1 3.5M16.5 17l-1 3.5",
        storm: CLOUD + "M12.5 15l-2.5 3.5h3.5L11 22.5M7 17l-.8 2.5M17.5 17l-.8 2.5",
        fog: "M4 9h13M7 13h13M3 17h14M9 5h9",
        sliders: "M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4",
        moods: "M12 4a8 8 0 1 0 0 16a8 8 0 1 0 0-16M4.5 13.5h15",
        play: "M8 5l11 7l-11 7z",
        stop: "M8.5 5v14M15.5 5v14",
        plus: "M12 6v12M6 12h12"
    };

    /** The colors of the sky through the day: minute, high up, at the horizon. */
    const HOURS = [
        [0, "#0a0f20", "#26335c"], [300, "#101832", "#3a4a78"], [375, "#42548c", "#f0946a"], [450, "#4f86c4", "#f6cfa0"], [600, "#2f7fd0", "#a9d6f7"],
        [1020, "#2f7fd0", "#a9d6f7"], [1170, "#5b6fa6", "#ffb865"], [1245, "#33396f", "#e8725a"], [1300, "#131b3d", "#4b4a86"], [1440, "#0a0f20", "#26335c"]
    ];

    const part = function (color, at) { return parseInt(color.slice(at, at + 2), 16); };

    const mix = function (from, to, share) {
        return "#" + [1, 3, 5].map(function (at) {
            const value = Math.round(part(from, at) + (part(to, at) - part(from, at)) * share);

            return (value < 16 ? "0" : "") + value.toString(16);
        }).join("");
    };

    const skyColor = function (minutes, row) {
        let i = 1;

        while (i < HOURS.length - 1 && HOURS[i][0] < minutes) { i += 1; }

        const from = HOURS[i - 1];
        const to = HOURS[i];

        return mix(from[row], to[row], (minutes - from[0]) / (to[0] - from[0]));
    };

    const isDay = function (minutes) { return minutes > DAWN_MIN && minutes < DUSK_MIN; };

    /** How high the sun or the moon stands, 0 to 1. */
    const height = function (minutes) {
        const share = isDay(minutes) ? (minutes - DAWN_MIN) / (DUSK_MIN - DAWN_MIN)
            : ((minutes - DUSK_MIN + DAY_MIN) % DAY_MIN) / (DAY_MIN - DUSK_MIN + DAWN_MIN);

        return Math.sin(Math.PI * share);
    };

    const div = function (parent, name, text) {
        const node = ACEUIAppLoader.dom.div({}, text);

        node.className = name;
        parent.appendChild(node);

        return node;
    };

    const rgba = function (color, alpha) { return "rgba(" + part(color, 1) + ", " + part(color, 3) + ", " + part(color, 5) + ", " + alpha.toFixed(2) + ")"; };

    /** Everything that depends on the settings. `get` reads one. */
    const kit = function (get) {
        const shade = function (color) { return get("colors") === "real" ? color : COLORS[get("colors")]; };
        const unlit = function (least) { return rgba("#ffffff", Math.max(least, get("unlit") / 100)); };
        const glow = function () { return get("glow") / 100; };

        const svg = function (name, color) {
            const path = function (stroke, width) {
                return "<path d=\"" + ICONS[name] + "\" fill=\"none\" stroke=\"" + stroke + "\" stroke-width=\"" + width
                    + "\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/>";
            };

            return "<svg viewBox=\"0 0 24 24\"><g opacity=\"0.35\">" + path("#000000", 3.2) + "</g>" + path(color, 1.7) + "</svg>";
        };

        /** A dot or a bar that is lit or not. The unlit one stays faintly visible. */
        const lamp = function (parent, name, color) {
            const node = div(parent, name);
            const lit = div(node, "sk-lit");
            const real = shade(color);

            node.style.backgroundColor = unlit(0);
            lit.style.backgroundColor = real;

            if (glow() > 0) { lit.style.boxShadow = "0 0 0.4em " + rgba(real, glow()); }

            return { node: node, light: function (on) { lit.style.opacity = on ? "1" : "0"; } };
        };

        /** The same for an icon. */
        const icon = function (parent, name, color) {
            const node = div(parent, "sk-icon");
            const off = div(node, "sk-face");
            const on = div(node, "sk-face");
            const real = shade(color);
            const shine = div(on, "sk-shine");

            off.innerHTML = svg(name, unlit(0.3));
            shine.style.backgroundImage = "radial-gradient(circle, " + rgba(real, glow() / 2) + " 0%, " + rgba(real, 0) + " 70%)";
            div(on, "sk-face").innerHTML = svg(name, real);

            return { node: node, light: function (lit) { on.style.opacity = lit ? "1" : "0"; off.style.opacity = lit ? "0" : "1"; } };
        };

        return { shade: shade, svg: svg, lamp: lamp, icon: icon, glow: glow };
    };

    ACEUIAppLoader.shared.register("kssky.draw", {
        div: div, kit: kit, mix: mix, rgba: rgba, isDay: isDay, height: height,
        /** A light color for that time of day, easy to see on any road. */
        dotColor: function (minutes) { return mix(skyColor(minutes, 2), "#dbe6ff", isDay(minutes) ? 0.2 : 0.45); },
        /** A small round picture of a sky. */
        picture: function (minutes, sky) {
            const grey = Math.min(0.75, (sky.clouds || 0) / 3.6 + (sky.rain || 0) * 0.2);
            const pale = Math.min(0.8, (sky.fog || 0) * 1.2);
            const high = mix(mix(skyColor(minutes, 1), isDay(minutes) ? "#7d8890" : "#10141b", grey), isDay(minutes) ? "#c9d0d3" : "#3a424b", pale);
            const low = mix(mix(skyColor(minutes, 2), isDay(minutes) ? "#b4bec4" : "#2a3644", grey), isDay(minutes) ? "#e4e8e9" : "#59636d", pale);

            return "linear-gradient(180deg, " + high + " 0%, " + low + " 100%)";
        }
    });
}());
