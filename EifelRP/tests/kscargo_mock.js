/*
 * Runs ingame/kscargo/kscargo.js on a made-up driving page.
 *
 *   node tests/kscargo_mock.js <kscargo.js> < scenario.json
 *
 * {signs, classes, file: the message at the start, age: its age in ms, taps: [ms], ignore: requests the game ignores,
 *  during: [{after, signs, on, file, closed}], ms}. `on` is the switch changed by the game itself; a `file` is kept
 * fresh until `closed`. Time is simulated. Prints every request, what was on the screen, the log without its
 * filler, how much log followed each line, when the file was read, and the electronics at the end.
 */
"use strict";

const fs = require("fs");
const vm = require("vm");

const plan = JSON.parse(fs.readFileSync(0, "utf8"));
const signs = Object.assign({ admin: true, flag: 0, spectator: false, player: true, activity: 0, kmh: 0, car: "a-1", drs: false }, plan.signs);
const classes = new Set(plan.classes || ["hud", "freeroam"]);
const out = { requests: [], shown: [], logs: [], filler: 0, phases: [], reads: 0 };
const timers = [];
const nodes = [];
const started = 1700000000000;
let electronics = { tc_level: 2, brake_bias: 0.6, is_ignition_on: true, is_drs_open: Boolean(plan.on) };
let ignore = plan.ignore || 0;
let now = started;
let file = plan.file ? Object.assign({ car: "a1", on: false, button: "", note: "" }, plan.file) : null;
let writtenAt = plan.age ? started - plan.age : 0; // 0: kept fresh

const add = function (fn, ms, every) { timers.push({ fn: fn, at: now + ms, every: every || 0 }); return timers.length; };

const window = {
    InSessionFlags: { Multiplayer: 128 },
    setInterval: function (fn, ms) { return add(fn, ms, ms); },
    setTimeout: function (fn, ms) { return add(fn, ms); },
    HUD: {
        MfdClient: {
            request: function (name, payload) {
                const values = JSON.parse(JSON.stringify(payload.electronics_values));

                out.requests.push([name, Object.keys(payload).join(), values.is_drs_open, now - started]);

                if (ignore > 0) { ignore -= 1; } else { add(function () { delete values.__Type; electronics = values; sync(); }, 60); }
            }
        }
    }
};

const sync = function () {
    window.ModelUIState = { is_admin: signs.admin, is_spectator: signs.spectator };
    window.ModelUISessionState = { end_session_flag: signs.flag };
    window.ModelUIFreeRoamState = { activity_data: { id: BigInt(signs.activity) } };
    window.ModelCurrentCar = {
        is_player_car: signs.player, player_car_id: signs.car, display_speed_kmh: signs.kmh, is_drs_available: false,
        low_frequency: signs.noElectronics ? {} : { electronics: signs.partial ? { is_drs_open: false } : Object.assign({}, electronics), electronics_is_modifiable: { is_drs_open: signs.drs } }
    };
};

sync();
vm.runInNewContext(fs.readFileSync(process.argv[2], "utf8"), {
    window: window,
    document: {
        body: { classList: { contains: function (name) { return classes.has(name); } }, appendChild: function (node) { nodes.push(node); } },
        createElement: function () { return { style: {}, addEventListener: function (name, fn) { this[name] = fn; }, remove: function () { } }; }
    },
    XMLHttpRequest: function () {
        this.open = function (method, url) { this.url = url; };
        this.send = function () {
            out.reads += 1;
            out.phases.push(now % 250);
            this.responseText = file ? JSON.stringify(Object.assign({ v: 1, at: writtenAt || now }, file)) : "";
            add(this.onload.bind(this), 5);
        };
    },
    ACEUIAppLoader: { app: function () { return { base: "kscargo/", mount: function (attach) { attach(); } }; } },
    console: { log: function (text) { if (/^KSCARGO \.+$/.test(text)) { out.filler += text.length; } else { out.logs.push(text); } } },
    Date: { now: function () { return now; } }
});

// createElement nodes: [0] the button, [1] the note. cssText is what hides them at first
nodes.forEach(function (node) { node.style.display = "none"; });

(plan.taps || []).forEach(function (ms) { add(function () { if (nodes[0].style.display === "block") { nodes[0].click({ stopPropagation: function () { } }); } }, ms); });
(plan.during || []).forEach(function (change) {
    add(function () {
        Object.assign(signs, change.signs);

        if ("on" in change) { electronics.is_drs_open = change.on; }

        if (change.file) { file = Object.assign({ car: "a1", on: false, button: "", note: "" }, change.file); writtenAt = 0; }

        if (change.closed) { writtenAt = now; }

        sync();
    }, change.after);
});

const end = now + (plan.ms || 20000);

for (;;) {
    const next = timers.filter(function (timer) { return timer.at <= end; }).sort(function (a, b) { return a.at - b.at; })[0];

    if (!next) { break; }

    now = next.at;
    next.at = next.every ? now + next.every : Infinity;
    next.fn();

    const open = nodes.filter(function (node) { return node.style.display === "block"; })[0];
    const text = open ? open.textContent : "";

    if (out.shown[out.shown.length - 1] !== text) { out.shown.push(text); }
}

process.stdout.write(JSON.stringify(Object.assign(out, { phases: Math.max.apply(null, out.phases.concat(0)), electronics: electronics })));
