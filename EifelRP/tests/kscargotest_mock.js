/*
 * Runs ingame/kscargotest/kscargotest.js on a made-up driving page.
 *
 *   node tests/kscargotest_mock.js <kscargotest.js> < scenario.json
 *
 * {signs, classes, taps: [[ms, "SHOW", "HIDE" or an object]], blind, ignore: requests the game ignores, during: [{after, signs, on}], ms}.
 * `signs` are the page's values, `on` is the game changing the switch by itself. Time is simulated.
 * `blind` taps while the buttons are hidden too. Prints every request, when the buttons showed and what
 * the last one said, what the text said, the electronics at the end and the log.
 */
"use strict";

const fs = require("fs");
const vm = require("vm");

const plan = JSON.parse(fs.readFileSync(0, "utf8"));
const signs = Object.assign({ admin: true, flag: 0, spectator: false, player: true, activity: 0, kmh: 0, car: "a-1", drs: false }, plan.signs);
const classes = new Set(plan.classes || ["hud", "freeroam"]);
const out = { requests: [], shown: [], texts: [], logs: [] };
const timers = [];
const started = 1700000000000;
let electronics = { tc_level: 2, brake_bias: 0.6, is_ignition_on: true, is_drs_open: false };
let ignore = plan.ignore || 0;
let now = started;
let panel = null;

const add = function (fn, ms, every) { timers.push({ fn: fn, at: now + ms, every: every || 0 }); return timers.length; };

const window = {
    InSessionFlags: { Multiplayer: 128 },
    setInterval: function (fn, ms) { return add(fn, ms, ms); },
    HUD: {
        MfdClient: {
            request: function (name, payload) {
                const values = JSON.parse(JSON.stringify(payload.electronics_values));

                out.requests.push([name, Object.keys(payload).join(), values.is_drs_open]);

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
        fuel_liter_current_quantity: 12.5, car_damage: { damage_front: 0.4 },
        low_frequency: signs.noElectronics ? {} : { electronics: signs.partial ? { is_drs_open: false } : Object.assign({}, electronics), electronics_is_modifiable: { is_drs_open: signs.drs } }
    };
};

sync();
vm.runInNewContext(fs.readFileSync(process.argv[2], "utf8"), {
    window: window,
    document: {
        body: { classList: { contains: function (name) { return classes.has(name); } }, appendChild: function (node) { panel = node; } },
        createElement: function () { return { style: {}, children: [], appendChild: function (node) { this.children.push(node); }, addEventListener: function (name, fn) { this[name] = fn; } }; }
    },
    ACEUIAppLoader: { app: function () { return { mount: function (attach) { attach(); } }; } },
    console: { log: function (text) { out.logs.push(text); } },
    Date: { now: function () { return now; } }
});

(plan.taps || []).forEach(function (tap) {
    add(function () {
        const node = panel.children.filter(function (child) { return child.click && child.textContent.indexOf(tap[1]) === 0; })[0];

        if (node && (plan.blind || panel.style.display === "block")) { node.click({ stopPropagation: function () { } }); }
    }, tap[0]);
});
(plan.during || []).forEach(function (change) {
    add(function () { Object.assign(signs, change.signs); if ("on" in change) { electronics.is_drs_open = change.on; } sync(); }, change.after);
});

const end = now + (plan.ms || 20000);

for (;;) {
    const next = timers.filter(function (timer) { return timer.at <= end; }).sort(function (a, b) { return a.at - b.at; })[0];

    if (!next) { break; }

    now = next.at;
    next.at = next.every ? now + next.every : Infinity;
    next.fn();

    const open = panel.style.display === "block";
    const shown = open ? panel.children[panel.children.length - 1].textContent.split(" ")[0] : "";
    const text = open ? panel.children[0].textContent : "";

    if (!out.shown.length || out.shown[out.shown.length - 1] !== shown) { out.shown.push(shown); }

    if (text && out.texts[out.texts.length - 1] !== text) { out.texts.push(text); }
}

process.stdout.write(JSON.stringify(Object.assign(out, { electronics: electronics })));
