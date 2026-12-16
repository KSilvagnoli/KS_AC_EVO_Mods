/*
 * Runs ingame/ksswapprobe/ksswapprobe.js on a made-up driving page.
 *
 *   node tests/ksswapprobe_mock.js <ksswapprobe.js> < scenario.json
 *
 * {cars: [{guid, name, state}], current, signs, classes, pressAt: [ms], ms, changeMs, silent: [names],
 *  during: [{after, signs}], reload: ms}. Time is simulated. Prints every request, when the button
 * showed, what the player was told and the log.
 */
"use strict";

const fs = require("fs");
const vm = require("vm");

const plan = JSON.parse(fs.readFileSync(0, "utf8"));
const source = fs.readFileSync(process.argv[2], "utf8");
const storage = new Map();
const out = { requests: [], shown: [], told: [], logs: [] };
const signs = Object.assign({ admin: true, flag: 0, spectator: false, player: true, activity: 0, kmh: 0 }, plan.signs);
const classes = new Set(plan.classes || ["hud", "is-admin", "is-player-car", "freeroam"]);
const timers = new Map();
let current = plan.current;
let now = 1700000000000;
let ids = 0;
let nodes = [];
let window = null;
const started = now;

const add = function (fn, ms, every) { ids += 1; timers.set(ids, { fn: fn, at: now + (ms || 0), every: every || 0 }); return ids; };

const sync = function () {
    window.ModelUIState = signs.noModels ? undefined : { is_admin: signs.admin, is_spectator: signs.spectator };
    window.ModelUISessionState = { end_session_flag: signs.flag };
    window.ModelUIFreeRoamState = signs.noRoam ? undefined : { activity_data: { id: BigInt(signs.activity) } };
    window.ModelCurrentCar = {
        is_player_car: signs.player, player_car_id: current, display_speed_kmh: signs.kmh, coord_x: 0.5, coord_y: 0.25,
        fuel_liter_current_quantity: current === plan.current ? 12.5 : 30, rpm: 900, gear: 1, total_km: 7, car_compass: 90,
        is_engine_running: current === plan.current, water_temperature_c: 88,
        tyre_lf: { tyre_pression: 27.5, tyre_temperature_c: current === plan.current ? 71 : 20 },
        car_damage: { damage_front: current === plan.current ? 3 : 0, damage_suspension_rr: 1.25 }
    };
};

const model = function (car) { return { car_guid: car.guid, name: car.name, ownership_state: car.state || "CarSelectionOwnerShipState_OWNED" }; };

const answerTo = function (name, payload) {
    if (name === "CurrentCar") { return { response: "ClientCommandsResponse_OK", model: model(plan.cars.filter(function (car) { return car.guid === current; })[0]) }; }

    if (name === "Models") { return { response: "ClientCommandsResponse_OK", car_model: plan.cars.map(model) }; }

    if (!plan.stuck) { add(function () { current = payload.model.car_guid; sync(); }, plan.changeMs || 2500); }

    return { response: "ClientCommandsResponse_OK" };
};

const open = function () {
    nodes = [];
    window = {
        InSessionFlags: { Multiplayer: 128 },
        setInterval: function (fn, ms) { return add(fn, ms, ms); },
        setTimeout: function (fn, ms) { return add(fn, ms, 0); },
        clearInterval: function (id) { timers.delete(id); },
        clearTimeout: function (id) { timers.delete(id); },
        ksUI: {
            request: function (space, name, callback, payload) {
                out.requests.push([space, name, payload.state || (payload.model && payload.model.car_guid) || ""].join(" ").trim());

                if ((plan.silent || []).indexOf(name) < 0) { add(function () { callback(answerTo(name, payload)); }, 20); }
            }
        }
    };
    sync();

    vm.runInNewContext(source, {
        window: window,
        document: {
            body: { classList: { contains: function (name) { return classes.has(name); } }, appendChild: function (node) { nodes.push(node); } },
            createElement: function () { return { style: {}, listeners: {}, remove: function () { }, addEventListener: function (name, fn) { this.listeners[name] = fn; } }; }
        },
        localStorage: {
            getItem: function (key) { return storage.has(key) ? storage.get(key) : null; },
            setItem: function (key, value) { storage.set(key, String(value)); },
            removeItem: function (key) { storage.delete(key); }
        },
        ACEUIAppLoader: { page: "hud.html", app: function () { return { mount: function (attach) { attach(); } }; } },
        console: { log: function (text) { out.logs.push(text); } },
        Date: { now: function () { return now; } }
    });
};

const settle = function () { return new Promise(function (resolve) { setImmediate(resolve); }); };

const main = async function () {
    open();
    (plan.pressAt || []).forEach(function (ms) {
        add(function () { if (plan.blind || nodes[0].style.display === "block") { nodes[0].listeners.click({ stopPropagation: function () { } }); } }, ms);
    });
    (plan.during || []).forEach(function (change) { add(function () { Object.assign(signs, change.signs); sync(); }, change.after); });

    if (plan.reload) { add(function () { timers.forEach(function (timer, id) { if (timer.every) { timers.delete(id); } }); open(); }, plan.reload); }

    const end = now + (plan.ms || 40000);

    for (;;) {
        let id = 0;

        timers.forEach(function (timer, key) { if (timer.at <= end && (!id || timer.at < timers.get(id).at)) { id = key; } });

        if (!id) { break; }

        const timer = timers.get(id);

        now = Math.max(now, timer.at);

        if (timer.every) { timer.at = now + timer.every; } else { timers.delete(id); }

        timer.fn();
        await settle();

        const shown = nodes[0].style.display === "block";

        if (!out.shown.length || out.shown[out.shown.length - 1][1] !== shown) { out.shown.push([now - started, shown]); }

        const text = nodes[1].textContent;

        if (text && text !== out.told[out.told.length - 1]) { out.told.push(text); }
    }

    process.stdout.write(JSON.stringify(Object.assign(out, { current: current, left: storage.get("ks-swap-probe") || null })));
};

main();
