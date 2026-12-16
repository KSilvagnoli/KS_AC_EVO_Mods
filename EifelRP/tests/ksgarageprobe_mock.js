/*
 * Runs ingame/ksgarageprobe/ksgarageprobe.js in a stand-in for the free roam garage or the HUD.
 *
 *   node tests/ksgarageprobe_mock.js <ksgarageprobe.js> < {"page", "press", "answers", "remembered"}
 *
 * Waits are cut to almost nothing. Prints what was logged and what was asked of the game.
 */
"use strict";

const fs = require("fs");
const vm = require("vm");

const scenario = JSON.parse(fs.readFileSync(0, "utf8"));
const LIP = "content\\cars\\ks_mazda_mx5_na\\presets\\parts\\mx5_rs_lip.compatiblepart";
const out = { logs: [], asked: [], remembered: scenario.remembered || {} };
let fitted = true;
let press = null;

const node = function () { return { style: {}, appendChild: function () {}, remove: function () {} }; };
const anchor = { parentNode: { insertBefore: function () { out.button = true; } }, nextSibling: null };

const context = {
    console: { log: function (text) { out.logs.push(text); } },
    location: { href: "coui://uiresources/" + scenario.page },
    document: { body: node(), createElement: node },
    setTimeout: function (fn, ms) { return setTimeout(fn, ms / 200); },
    clearTimeout: clearTimeout,
    VEHICLES: { getCurrent: function () { return Promise.resolve(); } },
    CurrentCar: { model: { name: "ks_mazda_mx5_na" } },
    ksUI: {
        request: function (prefix, name, callback, payload) {
            out.asked.push(prefix + name);

            if (!scenario.answers) { return; }

            if (name === "TogglePart" && payload.key === LIP) { fitted = !fitted; }

            setTimeout(function () {
                callback({
                    response: "CarCustomizationCommandsResponse_OK", oem_parts: [],
                    aftermarket_parts: [{ item: { key: LIP }, is_installed: fitted, kits: [], part_type: "CarPartType_Exterior_FrontBumperLip" }]
                });
            }, 1);
        }
    },
    ACEUIAppLoader: {
        app: function () {
            return {
                recall: function (key, other) { return key in out.remembered ? out.remembered[key] : other; },
                remember: function (key, value) { out.remembered[key] = value; },
                mount: function (attach) { attach(); }
            };
        },
        pages: {
            after: function (tag, method, fn) { fn({ querySelector: function () { return anchor; } }); return function () {}; },
            button: function (opts) { press = opts.onPress; out.label = opts.label; return node(); }
        }
    }
};

context.window = context;
vm.runInNewContext(fs.readFileSync(process.argv[2], "utf8"), context);

if (scenario.press) { press(); }

setTimeout(function () { out.fitted = fitted; process.stdout.write(JSON.stringify(out)); process.exit(0); }, 600);
