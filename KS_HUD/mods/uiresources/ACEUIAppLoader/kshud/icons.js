/*
 * KS HUD -- the icons, the same ones KS Dash Lights uses, drawn after the standard symbols every car uses.
 *
 * Each one is drawn on a 24 x 24 field. LINE is a path that is stroked, THIN a finer one, FILL one that is filled.
 */
(function () {
    const LINE = "line";
    const FILL = "fill";
    const THIN = "thin";

    const A = "M0 5 L1.7 0 L3.4 5 M0.7 3.4 H2.7";
    const B = "M0 0 V5 H1.6 C3.3 5 3.3 2.5 1.6 2.5 H0 M1.6 2.5 C3 2.5 3 0 1.6 0 H0";
    const S = "M2.8 0.6 C2.2 -0.2 0.3 -0.2 0.3 1.2 C0.3 2.8 2.9 2.2 2.9 3.8 C2.9 5.3 0.7 5.2 0 4.3";

    /** Moves a letter drawn at 0,0: the absolute commands M L H V C are all it knows. */
    const at = function (path, x, y) {
        return path.replace(/([MLHVC])([^MLHVC]*)/g, function (all, command, rest) {
            const numbers = rest.trim().split(/\s+/).filter(Boolean).map(Number);
            const moved = numbers.map(function (value, index) {
                const across = command === "H" || (command !== "V" && index % 2 === 0);

                return Number((value + (across ? x : y)).toFixed(2));
            });

            return command + moved.join(" ");
        });
    };

    const CIRCLE = function (x, y, r) {
        return "M" + (x - r) + " " + y + " A" + r + " " + r + " 0 1 1 " + (x + r) + " " + y
            + " A" + r + " " + r + " 0 1 1 " + (x - r) + " " + y + " Z";
    };

    const BRACKETS = "M4.3 5.2 C1.2 9 1.2 15 4.3 18.8 M19.7 5.2 C22.8 9 22.8 15 19.7 18.8";
    const LAMP = "M12.5 5 C18.5 4.6 21.8 8 21.8 12 C21.8 16 18.5 19.4 12.5 19 C11 15 11 9 12.5 5 Z";

    const ICONS = {
        left: [[FILL, "M11 3.5 L2 12 L11 20.5 V15.6 H22 V8.4 H11 Z"]],
        right: [[FILL, "M13 3.5 L22 12 L13 20.5 V15.6 H2 V8.4 H13 Z"]],
        hazard: [[LINE, "M12 3 L22 20.5 H2 Z M12 9.2 L16.6 17.3 H7.4 Z"]],
        headlights: [[LINE, LAMP + " M9 6.2 L2.5 8.4 M8.4 10 L2 12.2 M8.4 13.8 L2 16 M9 17.6 L2.5 19.8"]],
        highbeam: [[LINE, LAMP + " M9 6.5 H2.5 M8.4 10.2 H2 M8.4 13.8 H2 M9 17.5 H2.5"]],
        popups: [[LINE, "M1.8 20 V17.2 C1.8 15.6 3 15 4.4 15 H19.6 C21 15 22.2 15.6 22.2 17.2 V20 M4 15 V10.4 H8.6 V15 M15.4 15 V10.4 H20 V15 M12 11.6 V3.6 M9.2 6.4 L12 3.6 L14.8 6.4"]],
        rainlight: [[LINE, "M11.5 5 C5.5 4.6 2.2 8 2.2 12 C2.2 16 5.5 19.4 11.5 19 C13 15 13 9 11.5 5 Z M15 7 H22 M15.6 12 H22 M15 17 H22 M18.6 4 C16.8 6.7 20.4 8.8 18.6 11.5 C16.8 14.2 20.4 16.4 18.6 20"]],
        wipers: [[LINE, "M1.8 9.4 C7.5 4.2 16.5 4.2 22.2 9.4 L18.4 18.4 C14.4 16 9.6 16 5.6 18.4 Z M12 20.5 L7.6 8.8 M4.8 11.6 C6.6 9.6 9 8.6 11.6 8.7"]],
        parking: [[LINE, CIRCLE(12, 12, 6.8) + " " + BRACKETS + " M10.2 15.6 V8.4 H12.7 C15.6 8.4 15.6 12.6 12.7 12.6 H10.2"]],
        fuel: [[LINE, "M4 20.5 V5 C4 3.8 4.8 3.2 5.8 3.2 H11.6 C12.6 3.2 13.4 3.8 13.4 5 V20.5 M2.6 20.5 H14.8 M13.4 12 H15 C16.2 12 16.6 12.8 16.6 13.8 V16.6 C16.6 18.8 20.4 18.8 20.4 16.6 V9 L17 5.4"], [FILL, "M6 5.4 H11.4 V10 H6 Z"]],
        engine: [[LINE, "M7.6 8.2 H9.8 V6 M7.6 5.6 H14 M11.8 6 V8.2 H14.8 L17 10.6 H18.6 V9 H21.6 V17.4 H18.6 V15.6 H17.4 L15.2 18.6 H8.6 L6.4 16.2 H4.6 V10.6 H6.2 Z M4.6 13.4 H2 M2 10.6 V16.2"]],
        oil: [[LINE, "M5.4 10 H13.6 L15.4 11.6 L22 8.6 L15.6 17.6 H5.4 Z M9.4 10 V7.4 M7 7.4 H11.8 M5.4 11.6 L2.2 9.8 V13"], [FILL, "M21.6 12.8 C22.8 14.7 23.2 15.4 23.2 16.2 A1.6 1.6 0 0 1 20 16.2 C20 15.4 20.4 14.7 21.6 12.8 Z"]],
        battery: [[LINE, "M2.6 7.4 H21.4 V19 H2.6 Z M4.8 7.2 V5 H8.4 V7.2 M15.6 7.2 V5 H19.2 V7.2 M5 13 H9 M15 13 H19 M17 11 V15"]],
        temperature: [[LINE, "M10.4 13.4 V4.2 C10.4 2 13.6 2 13.6 4.2 V13.4 M13.6 5.6 H16.8 M13.6 9.2 H16.8 M2 18 C3.6 16.4 5 16.4 6.6 18 M17.4 18 C19 16.4 20.4 16.4 22 18 M2 21.6 C4 20 5.4 20 7.4 21.6 C9.4 23 10.6 23 12 21.6 C14 20 15.4 20 17.2 21.6 C18.8 22.8 20.4 22.8 22 21.6"], [FILL, CIRCLE(12, 16, 3.1)]],
        belt: [[FILL, CIRCLE(13, 4.6, 2.9)], [LINE, "M8.4 21.4 L9 11.8 C9.2 9.6 10.8 8.8 13 8.8 C15.2 8.8 16.8 9.6 17 11.8 L17.6 21.4 Z M16.6 10.2 L8.6 19.6 M6.8 14 L4.2 21.4 H17.6"]],
        tires: [[LINE, "M6.6 19 C2.6 15 2.6 8.4 5.4 3.6 M17.4 19 C21.4 15 21.4 8.4 18.6 3.6 M5.6 19 H18.4 M7.4 19 V21.6 M10.4 19 V21.6 M13.6 19 V21.6 M16.6 19 V21.6 M12 5.6 V12.2"], [FILL, CIRCLE(12, 15.4, 1.2)]],
        brakes: [[LINE, CIRCLE(12, 12, 6.8) + " M4.6 4.8 L3.5 6.6 M2.6 8.6 L2 11 M2 13 L2.6 15.4 M3.5 17.4 L4.6 19.2 M19.4 4.8 L20.5 6.6 M21.4 8.6 L22 11 M22 13 L21.4 15.4 M20.5 17.4 L19.4 19.2"], [FILL, CIRCLE(12, 12, 1.7)]],
        service: [[LINE, "M14.4 10.6 C13.4 7.4 15.6 3.4 19.6 3.2 L16.8 6.4 L17.6 8.4 L19.8 8.8 L22 5.8 C22.6 9.6 19.2 12.6 15.4 11.8 L7.2 20.4 C5 22.4 1.8 19.4 4 17 Z"]],
        airbag: [[FILL, CIRCLE(7, 5, 2.7)], [LINE, "M4 10 V18 C4 19.4 4.8 20 6 20 H14.4 M4.2 10 C6 8.6 8.4 9.4 8.8 11.4 L9.4 14.6 H13 M14 20 L16.4 22.4 " + CIRCLE(17, 9.4, 4.6)]],
        abs: [[LINE, CIRCLE(12, 12, 8) + " M2.8 6 C0.6 9.6 0.6 14.4 2.8 18 M21.2 6 C23.4 9.6 23.4 14.4 21.2 18"], [THIN, at(A, 5.9, 9.5) + " " + at(B, 10.7, 9.5) + " " + at(S, 14.9, 9.5)]],
        stability: [[LINE, "M4.4 10.8 L6.2 5.6 C6.6 4.4 7.2 4 8.4 4 H15.6 C16.8 4 17.4 4.4 17.8 5.6 L19.6 10.8 V14.4 H4.4 Z M4.4 9.8 H19.6 M8.6 16.6 C5.6 18 11 19.6 7.4 22 M16.6 16.6 C13.6 18 19 19.6 15.4 22"], [FILL, CIRCLE(7.6, 12, 1) + " " + CIRCLE(16.4, 12, 1)]],
        reverse: [[LINE, CIRCLE(12, 12, 9.4) + " M9 16.8 V7.2 H12.6 C16 7.2 16 12.2 12.6 12.2 H9 M12.4 12.2 L15.6 16.8"]],
        shift: [[FILL, "M12 2.6 L20 11.4 H15.2 V17 H8.8 V11.4 H4 Z M8.8 18.8 H15.2 V21.4 H8.8 Z"]],
        speed: [[LINE, "M4.6 19.4 C-0.2 14.6 1 7.6 6 4.6 C9.8 2.2 14.2 2.2 18 4.6 C23 7.6 24.2 14.6 19.4 19.4 M12 14 L17 8.4 M4.6 12.6 H6.4 M7.2 6.8 L8.2 8.2 M12 5 V6.8 M17.6 12.6 H19.4"], [FILL, CIRCLE(12, 14, 1.8)]],
        pedal: [[LINE, CIRCLE(12, 12, 9.6)], [FILL, "M10.4 5.2 C13.6 4.6 15.4 6.6 15 9.6 C14.8 11.2 14.2 12.4 14.2 13.6 H9.8 C9.8 11.6 8.4 10 8.4 8 C8.4 6.4 9.2 5.4 10.4 5.2 Z M9.9 15 H14.2 C14.4 19.6 10 19.6 9.9 15 Z"]],
        ice: [[LINE, "M12 2 V22 M3.3 7 L20.7 17 M3.3 17 L20.7 7 M9 3.6 L12 6.4 L15 3.6 M9 20.4 L12 17.6 L15 20.4 M3 10.4 L6.9 9.1 L6 5.1 M21 13.6 L17.1 14.9 L18 18.9 M3 13.6 L6.9 14.9 L6 18.9 M21 10.4 L17.1 9.1 L18 5.1"]],
        pump: [[LINE, "M1.6 12 H4 C4 6 9 6 9 12 C9 17 6 17 6 12 C6 6 12.4 6 12.4 12 C12.4 17 9.4 17 9.4 12 C9.4 6 15.8 6 15.8 12 C15.8 17 12.8 17 12.8 12 C12.8 6 20 6 20 12 H22.4"]],
        fan: [[LINE, CIRCLE(12, 12, 10)], [FILL, CIRCLE(12, 12, 1.6) + " M12 10 C9 8 9.6 4 12.6 3.8 C15.4 3.8 15.2 7.4 12 10 Z M14 12 C16 9 20 9.6 20.2 12.6 C20.2 15.4 16.6 15.2 14 12 Z M12 14 C15 16 14.4 20 11.4 20.2 C8.6 20.2 8.8 16.6 12 14 Z M10 12 C8 15 4 14.4 3.8 11.4 C3.8 8.6 7.4 8.8 10 12 Z"]],
        cargo: [[LINE, "M12 2.8 L21 7.2 V16.8 L12 21.2 L3 16.8 V7.2 Z M3 7.2 L12 11.6 L21 7.2 M12 11.6 V21.2 M7.4 5 L16.4 9.4 V13"]]
    };

    const WIDTH = { line: 1.6, thin: 1.05 };
    const EDGE = 1.5;

    const draw = function (part, color, wider) {
        const line = part[0] === FILL ? 0 : WIDTH[part[0]];
        const stroke = line + wider;

        return "<path d=\"" + part[1] + "\" fill=\"" + (line ? "none" : color) + "\""
            + (stroke ? " stroke=\"" + color + "\" stroke-width=\"" + stroke + "\" stroke-linecap=\"round\" stroke-linejoin=\"round\"" : "") + "/>";
    };

    /** The icon in one color, as markup. With an edge it has a thin dark outline, so it reads on a bright road too. */
    const svg = function (name, color, edge) {
        const under = edge ? "<g opacity=\"0.4\">" + ICONS[name].map(function (part) { return draw(part, "#000000", EDGE); }).join("") + "</g>" : "";

        return "<svg viewBox=\"0 0 24 24\">" + under + ICONS[name].map(function (part) { return draw(part, color, 0); }).join("") + "</svg>";
    };

    ACEUIAppLoader.shared.register("kshud.icons", { svg: svg, names: Object.keys(ICONS) });
}());
