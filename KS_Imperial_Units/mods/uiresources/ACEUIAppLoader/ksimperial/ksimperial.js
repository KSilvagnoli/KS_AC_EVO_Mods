/*
 * KS Imperial Units -- shows Assetto Corsa EVO's speed, distances, fuel, air temperature, car mileage
 * and car specifications in imperial (US) units. Display only: it never writes to a game model or sends a command.
 *
 * Each stock display is hidden and a twin with a converted binding is put right after it, so
 * switching the app off simply removes the twins and shows the originals again. The one
 * exception is the owned-car list: its rows are stamped out from a list binding, so its markup
 * is converted before it is drawn and a change shows the next time that page opens.
 */
(function () {
    const me = ACEUIAppLoader.app("ksimperial");
    const pages = ACEUIAppLoader.pages;

    if (!pages) {
        me.log("needs ACE UI App Loader 0.28.0 or newer; this is " + ACEUIAppLoader.VERSION);

        return;
    }

    const KM_TO_MI = "0.621371";
    const L_TO_GAL = "0.264172";
    const DONE_ATTR = "data-ksimperial";
    const CAR = "{{ModelCurrentCar}}";

    // The game sends its own mph value; it is compared with km/h once while moving.
    const CHECK_EVERY_MS = 1000;
    const CHECK_ABOVE_KMH = 30;
    const CHECK_TOLERANCE_MPH = 2;

    const TEMPERATURE_F = "(Math.round({{ModelCurrentCar.air_temperature_c}} * 1.8 + 32) + '°F')";
    const GAME_MPH = "{{ModelCurrentCar.display_speed_mph}}";
    const COMPUTED_MPH = "Math.round({{ModelCurrentCar.display_speed_kmh}} * " + KM_TO_MI + ")";

    const FUEL = CAR + ".fuel_liter_current_quantity";
    const TANK = "(" + FUEL + " / Math.max(" + CAR + ".fuel_liter_current_quantity_percent, 0.001))";

    const LIST_STOCK = "<span data-bind-value=\"{{item}}.total_km.toFixed(1)\"></span> km";
    const LIST_MILES = "<span data-bind-value=\"({{item}}.total_km * " + KM_TO_MI + ").toFixed(1)\"></span> mi";

    const UNIT = "CarSpecs_UnitsEnum_";
    const KEY = "CarSpecs_KeyEnum_";
    const ACCELERATION = KEY + "ACCELERATION";
    const ACCELERATION_LABEL = "0-62 MPH";   // the same run: 100 km/h is 62 mph

    /** The car specifications that have a US unit. The game labels its power figure PS. */
    const SPEC_UNITS = {};

    SPEC_UNITS[UNIT + "POWER_HORSEPOWER_US"] = { factor: 0.986320, digits: 0, unit: "hp" };
    SPEC_UNITS[UNIT + "TORQUE_NEWTON_METER"] = { factor: 0.737562, digits: 0, unit: "lb-ft" };
    SPEC_UNITS[UNIT + "WEIGHT_KILOGRAMS"] = { factor: 2.204623, digits: 0, unit: "lb" };
    SPEC_UNITS[UNIT + "SPEED_KILOMETRES_PER_HOUR"] = { factor: 0.621371, digits: 0, unit: "mph" };
    SPEC_UNITS[UNIT + "PRESSURE_BARS"] = { factor: 14.503774, digits: 1, unit: "PSI" };
    SPEC_UNITS[UNIT + "LENGTH_MILLIMETRES"] = { factor: 0.0393701, digits: 1, unit: "in" };
    SPEC_UNITS[UNIT + "LENGTH_CENTIMETRES"] = { factor: 0.393701, digits: 1, unit: "in" };
    SPEC_UNITS[UNIT + "LENGTH_METERS"] = { factor: 3.28084, digits: 1, unit: "ft" };

    /** Litres stay litres for engine size, as on a US spec sheet; only the tank is in gallons. */
    const TANK_SPEC = { factor: 0.264172, digits: 1, unit: "gal" };
    const TANK_KEY = KEY + "FUEL_TANK_CAPACITY";
    const RATIO_KEY = KEY + "WEIGHT_TO_POWER_RATIO";

    /** The labels are written just after the values; a second pass catches a slow frame. */
    const LABEL_DELAYS_MS = [0, 100];

    const M_TO_FT = 3.28084;
    const FT_PER_MI = 5280;
    const FEET_BELOW = 1000;
    const FEET_STEP = 10;

    let useGameMph = true;

    const gallons = function (litres, digits) {
        return "(" + litres + " * " + L_TO_GAL + ").toFixed(" + digits + ")";
    };

    /** Hide `stock`, put a twin with `expression` after it. Returns { twin, undo }, or null. */
    const twinOf = function (stock, expression) {
        if (!stock || stock.hasAttribute(DONE_ATTR)) { return null; }

        const twin = document.createElement(stock.tagName.toLowerCase());
        const condition = stock.getAttribute("data-bind-if");

        twin.className = stock.className;
        twin.setAttribute(DONE_ATTR, "twin");
        if (condition) { twin.setAttribute("data-bind-if", condition); }
        twin.setAttribute("data-bind-value", expression);

        stock.setAttribute(DONE_ATTR, "stock");
        // a class, not an inline style: data-bind-if writes the inline display itself
        stock.classList.add("ksimperial-hidden");
        stock.parentNode.insertBefore(twin, stock.nextSibling);

        return {
            twin: twin,
            undo: function () {
                if (twin.parentNode) { twin.parentNode.removeChild(twin); }

                stock.classList.remove("ksimperial-hidden");
                stock.removeAttribute(DONE_ATTR);
            }
        };
    };

    /** Change the first text node under `parent` that reads `from`. Returns its undo, or null. */
    const relabel = function (parent, from, to) {
        const node = ACEUIAppLoader.toArray(parent.childNodes).filter(function (n) {
            return n.nodeType === 3 && n.nodeValue.trim() === from;
        })[0];

        if (!node) { return null; }

        const before = node.nodeValue;

        node.nodeValue = before.replace(from, to);

        return function () { node.nodeValue = before; };
    };

    const undoAll = function (undos) {
        return function () {
            undos.forEach(function (undo) { if (undo) { undo(); } });
        };
    };

    const speed = function (hud) {
        const unit = hud.querySelector(".speed .unit");
        const stock = hud.querySelector(".speed .value");
        const swap = unit ? twinOf(stock, useGameMph ? GAME_MPH : COMPUTED_MPH) : null;

        if (!swap) { return null; }

        const unitBefore = unit.textContent;

        unit.textContent = "mph";
        // the widget colours the number while the pit limiter is on through this field
        hud.speed_value = swap.twin;

        return undoAll([swap.undo, function () {
            unit.textContent = unitBefore;
            hud.speed_value = stock;
        }]);
    };

    const hudFuel = function (hud) {
        const tank = twinOf(hud.querySelector(".fuelbar .fuel"), gallons(FUEL, 1) + " + 'gal'");
        const perLap = twinOf(hud.querySelector(".fuelbar .perlap"), gallons(CAR + ".fuel_liter_per_lap", 2));

        return undoAll([tank && tank.undo, perLap && perLap.undo]);
    };

    const pumpFuel = function (poi) {
        const swap = twinOf(poi.querySelector(".current-poi-interaction-fuel"),
            "'(' + " + gallons(FUEL, 1) + " + '-' + " + gallons(TANK, 1) + " + ' gal)'");

        return swap ? swap.undo : null;
    };

    const airTemperature = function (widget) {
        const swap = twinOf(widget.querySelector(".weather .temperature"), TEMPERATURE_F);

        return swap ? swap.undo : null;
    };

    /** "850 ft" up close, "3.1 mi" from a thousand feet on. */
    const distanceText = function (meters) {
        const feet = meters * M_TO_FT;

        return feet < FEET_BELOW ? Math.round(feet / FEET_STEP) * FEET_STEP + " ft" : (feet / FT_PER_MI).toFixed(1) + " mi";
    };

    /** The list beside the free roam map. A row keeps its contents in `dfrag` while it is scrolled out of view. */
    const mapList = function (page) {
        const undos = ACEUIAppLoader.toArray(page.poiItemElements).map(function (item) {
            const inside = function () { return item.querySelector(".poi-item-distance") || (item.dfrag && item.dfrag.querySelector(".poi-item-distance")); };
            const box = item.poi && typeof item.poi.distance === "number" ? inside() : null;

            if (!box) { return null; }

            const before = box.textContent;

            box.textContent = distanceText(item.poi.distance);

            return function () { box.textContent = before; };
        });

        return undoAll(undos);
    };

    /** The marker over the next checkpoint. The game writes meters, so a text of ours stands in for it. */
    const checkpoint = function (hud) {
        const filters = hud.filters;
        const original = filters ? filters.hud_set_poi_overlay_icon : null;

        if (typeof original !== "function") { return null; }

        const convert = function (index, poi) {
            const result = original(index, poi);
            const stock = hud.querySelector(".poi-" + index + " .poi-item-distance:not([" + DONE_ATTR + "=twin])");

            if (!stock || !poi) { return result; }

            let twin = stock.parentNode.querySelector("[" + DONE_ATTR + "=twin]");

            if (!twin) {
                twin = document.createElement("div");
                twin.className = stock.className;
                twin.setAttribute(DONE_ATTR, "twin");
                stock.classList.add("ksimperial-hidden");
                stock.parentNode.insertBefore(twin, stock.nextSibling);
            }

            const text = distanceText(poi.distance);

            if (twin.textContent !== text) { twin.textContent = text; }

            return result;
        };

        filters.hud_set_poi_overlay_icon = convert;

        return function () {
            if (filters.hud_set_poi_overlay_icon === convert) { filters.hud_set_poi_overlay_icon = original; }

            ACEUIAppLoader.toArray(hud.querySelectorAll("[" + DONE_ATTR + "=twin]")).forEach(function (twin) {
                if (twin.previousSibling) { twin.previousSibling.classList.remove("ksimperial-hidden"); }

                twin.parentNode.removeChild(twin);
            });
        };
    };

    const odometer = function (model) {
        return function (page) {
            const undos = ACEUIAppLoader.toArray(page.querySelectorAll(".odometer")).map(function (box) {
                const stock = box.querySelector("span");

                // only the one display this expression belongs to; anything else stays as it is
                if (!stock || (stock.getAttribute("data-bind-value") || "").indexOf(model + ".total_km") !== 0) { return null; }

                const label = relabel(box, "km", "mi");
                const swap = label ? twinOf(stock, "(" + model + ".total_km * " + KM_TO_MI + ").toFixed(1)") : null;

                return undoAll([label, swap && swap.undo]);
            });

            return undoAll(undos);
        };
    };

    const specFor = function (item) {
        if (item.key === TANK_KEY) { return item.units === UNIT + "VOLUME_LITRES" ? TANK_SPEC : null; }

        // a ratio of two units: leave it exactly as the game gives it
        if (item.key === RATIO_KEY) { return null; }

        return SPEC_UNITS[item.units] || null;
    };

    /** Have the game fill in the selected car's details again. */
    const refreshCar = function () {
        if (!window.SelectedCar || !window.engine || typeof engine.updateWholeModel !== "function") { return; }

        engine.updateWholeModel(window.SelectedCar);

        if (typeof engine.synchronizeModels === "function") { engine.synchronizeModels(); }
    };

    /**
     * The specifications panel. Values come through one page function, wrapped here; unit names
     * are plain text beside them. A row's unit is changed only when the value standing in it is
     * the one converted here, so a number and its unit can never disagree.
     */
    const specs = function (page) {
        const filters = page.filters;
        const original = filters ? filters.getSpecValue : null;

        if (typeof original !== "function") { return null; }

        const made = {};
        let timers = [];
        let active = true;

        const setText = function (node, text) {
            if (node && node.textContent !== text) { node.textContent = text; }
        };

        const label = function () {
            const byLabel = {};

            Object.keys(made).forEach(function (key) { byLabel[engine.translate(key).trim()] = made[key]; });
            byLabel[ACCELERATION_LABEL] = made[ACCELERATION];

            ACEUIAppLoader.toArray(page.querySelectorAll(".specs .entry")).forEach(function (row) {
                const name = row.querySelector(".label");
                const value = row.querySelector(".value");
                const entry = name ? byLabel[name.textContent.trim()] : null;

                if (!entry || !value || value.textContent.trim() !== entry.text) { return; }

                setText(row.querySelector(".unit"), active && entry.unit ? entry.unit : engine.translate(entry.units));

                if (entry.key === ACCELERATION) {
                    setText(name, active ? ACCELERATION_LABEL : engine.translate(ACCELERATION));
                }
            });
        };

        const labelSoon = function () {
            if (timers.length > 0) { return; }

            timers = LABEL_DELAYS_MS.map(function (ms, i) {
                return window.setTimeout(function () {
                    if (i === LABEL_DELAYS_MS.length - 1) { timers = []; }

                    ACEUIAppLoader.safely("ksimperial: spec labels", label);
                }, ms);
            });
        };

        const convert = function (item) {
            const stock = original(item);
            const spec = active ? specFor(item) : null;
            const usable = Boolean(spec) && typeof item.value === "number";
            const shown = usable ? (item.value * spec.factor).toFixed(spec.digits) : stock;

            made[item.key] = { key: item.key, units: item.units, text: String(shown), unit: usable ? spec.unit : "" };
            labelSoon();

            return shown;
        };

        filters.getSpecValue = convert;
        refreshCar();

        return function () {
            // the wrapper stays in place long enough to put the metric labels back with the values
            active = false;
            refreshCar();
            window.setTimeout(function () {
                if (!active && filters.getSpecValue === convert) { filters.getSpecValue = original; }
            }, LABEL_DELAYS_MS[LABEL_DELAYS_MS.length - 1] + 100);
        };
    };

    /** Runs just before the page is drawn, while its markup is still a string. */
    const carList = function (page) {
        if (typeof page.template === "string") { page.template = page.template.split(LIST_STOCK).join(LIST_MILES); }
    };

    const HOOKS = [
        { key: "speed", tag: "ks-hudspeedo-radial", fn: speed },
        { key: "distance", tag: "ks-page-freeroam-map", method: "populate", existing: true, fn: mapList },
        { key: "distance", tag: "ks-hud-poi-overlay", fn: checkpoint },
        { key: "fuel", tag: "ks-hudspeedo-radial", fn: hudFuel },
        { key: "fuel", tag: "ks-hud-current-poi", fn: pumpFuel },
        { key: "temperature", tag: "ks-sessionbanner", fn: airTemperature },
        { key: "temperature", tag: "ks-weatherinfo", fn: airTemperature },
        { key: "mileage", tag: "ks-page-vehicleselection", fn: odometer("{{SelectedCar}}") },
        { key: "specs", tag: "ks-page-vehicleselection", fn: specs },
        { key: "mileage", tag: "ks-page-singleplayer-hub", fn: odometer("{{CurrentCar}}.model") },
        { key: "mileage", tag: "ks-page-freeroam-singleplayer-hub", fn: odometer("{{CurrentCar}}.model") },
        { key: "mileage", tag: "ks-page-modelselection", method: "skipBecauseOfDataBindIf", fn: carList }
    ];

    const options = ACEUIAppLoader.settings.define("ksimperial", [
        {
            key: "speed", type: "toggle", label: "Speed in mph", value: true,
            hint: "The speedometer on your screen. 100 km/h shows as 62 mph."
        },
        {
            key: "distance", type: "toggle", label: "Distances in miles and feet", value: true,
            hint: "The list on the big map and the next checkpoint. 5 km shows as 3.1 mi, 100 m as 330 ft."
        },
        {
            key: "fuel", type: "toggle", label: "Fuel in US gallons", value: true,
            hint: "The fuel gauge and the gas station. 45 liters show as 11.9 gallons."
        },
        {
            key: "temperature", type: "toggle", label: "Air temperature in °F", value: true,
            hint: "The weather display. 20 \u00b0C shows as 68 \u00b0F."
        },
        {
            key: "mileage", type: "toggle", label: "Car mileage in miles", value: true,
            hint: "How far a car has been driven. 1,000 km show as 621 miles."
        },
        {
            key: "specs", type: "toggle", label: "Car specifications (hp, lb-ft, lb, mph)", value: true,
            hint: "The numbers when you choose a car: power, torque, weight and top speed."
        }
    ], { width: "26rem", hints: "footer" });

    const release = function (state) {
        state.offs.splice(0).forEach(function (off) { off(); });
    };

    const apply = function (state) {
        release(state);
        HOOKS.forEach(function (hook) {
            if (!ACEUIAppLoader.settings.get("ksimperial", hook.key)) { return; }

            state.offs.push(pages.after(hook.tag, hook.method || "onTemplateLoaded", hook.fn, { owner: "ksimperial", existing: hook.existing }));
        });
    };

    /** Once the car is moving, check the game's mph against its km/h and say so in the log. */
    const checkSpeed = function (state) {
        const car = window.ModelCurrentCar;

        if (!car || !(car.display_speed_kmh > CHECK_ABOVE_KMH)) { return; }

        const expected = car.display_speed_kmh * Number(KM_TO_MI);
        const good = Math.abs(car.display_speed_mph - expected) <= CHECK_TOLERANCE_MPH;

        window.clearInterval(state.timer);
        state.timer = 0;
        me.log("speed check: " + car.display_speed_kmh + " km/h, game says " + car.display_speed_mph + " mph: "
            + (good ? "ok" : "wrong, converting from km/h instead"));

        if (!good) {
            useGameMph = false;
            apply(state);
        }
    };

    const attach = function () {
        const style = document.createElement("style");
        const state = { offs: [], timer: 0, style: style, unlisten: null };

        style.textContent = ".ksimperial-hidden { display: none !important; }"
            + " [data-ksimperial=twin] { white-space: nowrap; }";
        document.head.appendChild(style);
        apply(state);
        state.unlisten = ACEUIAppLoader.settings.onChange("ksimperial", function () { apply(state); });

        if (ACEUIAppLoader.page === ACEUIAppLoader.HUD_PAGE && useGameMph) {
            state.timer = window.setInterval(function () { checkSpeed(state); }, CHECK_EVERY_MS);
        }

        me.log("on: " + HOOKS.map(function (h) { return h.key; }).filter(function (k, i, all) {
            return all.indexOf(k) === i && options[k];
        }).join(", "));

        return state;
    };

    const detach = function (state) {
        if (state.timer) { window.clearInterval(state.timer); }

        state.unlisten();
        release(state);

        if (state.style.parentNode) { state.style.parentNode.removeChild(state.style); }
    };

    me.mount(attach, detach);
}());
