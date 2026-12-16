/*
 * Runs ingame/ksweight/ksweight.js through a list of game pages.
 *
 *   node tests/ksweight_mock.js <ksweight.js> < scenario.json
 *
 * Each step is one page load: {page, path, ms, file, ...signs}. What the page says about the
 * session starts as single player free roam and `signs` changes it. `file` is weight.json at that
 * moment, with `age` in ms in place of the time. A list in `during` changes things while the page
 * is open: {after, set}. Local storage lives on between pages. Time is simulated. Prints every
 * command the game got, per step, and the log.
 */
"use strict";

const fs = require("fs");
const vm = require("vm");

const steps = JSON.parse(fs.readFileSync(0, "utf8"));
const source = fs.readFileSync(process.argv[2], "utf8");
const storage = new Map();
const logs = [];
const badReads = [];
let now = 1700000000007;

const run = function (step) {
    const page = step.page;
    const sent = [];
    const timers = new Map();
    const listeners = {};
    const signs = Object.assign({ admin: true, flag: 0, spectator: false, car: "car-1", player: true }, step.signs);
    const classes = new Set(step.classes || (page === "hud.html" ? ["hud", "is-admin", "is-player-car", "freeroam"] : ["ingame", "singleplayer", "is-admin", "freeroam"]));
    let file = step.file || null;
    let ids = 0;
    let app = null;

    const add = function (fn, ms, every) { ids += 1; timers.set(ids, { fn: fn, at: now + (ms || 0), every: every || 0 }); return ids; };

    const window = {
        InSessionFlags: { Multiplayer: 128 },
        ModelMenuState: { path: step.path || "main/main" },
        engine: { on: function (name, fn) { listeners[name] = fn; return { clear: function () { delete listeners[name]; } }; } },
        setInterval: function (fn, ms) { return add(fn, ms, ms); },
        setTimeout: function (fn, ms) { return add(fn, ms, 0); },
        clearInterval: function (id) { timers.delete(id); },
        ksUI: {
            requestNoResponse: function (space, name, data) {
                sent.push([space, name, data.message].join(" "));

                // the game's answer holds a BigInt
                if (listeners.UIChatMessage) { listeners.UIChatMessage({ timestamp: BigInt(now), msg_text: data.message }); }
            }
        }
    };

    const sync = function () {
        window.ModelUIState = signs.noModels ? undefined : { is_admin: signs.admin, is_spectator: signs.spectator };
        window.ModelUISessionState = signs.noModels ? undefined : { end_session_flag: signs.flag };
        window.ModelCurrentCar = page === "hud.html" ? { is_player_car: signs.player, player_car_id: signs.car } : undefined;
    };

    sync();

    class Request {
        open(method, url) { this.url = url; }

        send() {
            if (now % 250 >= 40) { badReads.push(now); }

            const self = this;

            add(function () {
                if (!file) { self.onerror(); return; }

                self.responseText = file.raw || JSON.stringify({ v: 1, at: now - (file.age || 0), kg: file.kg });
                self.onload();
            }, 3);
        }
    }

    const context = {
        window: window,
        document: { body: { classList: { contains: function (name) { return classes.has(name); } } } },
        localStorage: {
            getItem: function (key) { return storage.has(key) ? storage.get(key) : null; },
            setItem: function (key, value) { storage.set(key, String(value)); },
            removeItem: function (key) { storage.delete(key); }
        },
        ACEUIAppLoader: {
            page: page,
            app: function () { return { base: "apps/ksweight/", mount: function (attach, detach) { app = { detach: detach, state: attach() }; } }; }
        },
        XMLHttpRequest: Request,
        console: { log: function (text) { logs.push(text); } },
        Date: { now: function () { return now; } }
    };

    vm.runInNewContext(source, context);

    (step.during || []).forEach(function (change) {
        add(function () {
            if ("file" in change.set) { file = change.set.file; }

            if (change.set.signs) { Object.assign(signs, change.set.signs); sync(); }

            (change.set.classes || []).forEach(function (name) { classes.add(name); });

            if (change.set.switchOff) { app.detach(app.state); }
        }, change.after);
    });

    const end = now + (step.ms || 10000);

    for (;;) {
        let next = null;

        timers.forEach(function (timer, id) { if (timer.at <= end && (!next || timer.at < next.timer.at)) { next = { id: id, timer: timer }; } });

        if (!next) { break; }

        now = Math.max(now, next.timer.at);

        if (next.timer.every) { next.timer.at = now + next.timer.every; } else { timers.delete(next.id); }

        next.timer.fn();
    }

    now = end;

    return sent;
};

const sent = steps.map(run);

process.stdout.write(JSON.stringify({ sent: sent, logs: logs, badReads: badReads, remembered: storage.get("ks-weight-sent") || null }));
