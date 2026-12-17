/*
 * Runs ingame/ksworkshop/ksworkshop.js in a small stand-in for the game's paint shop page.
 *
 *   node tests/ksworkshop_mock.js <ksworkshop.js> < scenario.json
 *
 * The stand-in follows what components.js and the game do (see research/free_roam_customizing.md):
 * a request is a switch, the lists come back with the answer, only the first part of a kit is
 * listed, and a request sent while the car is redrawn is dropped without an answer. Time is
 * simulated, so a run takes no real time. Prints the log lines and what is fitted at the end.
 *
 * With "list" in the scenario it stands in for the car list of the garage instead, and prints the
 * titles of the cars.
 */
"use strict";

const fs = require("fs");
const vm = require("vm");

const scenario = JSON.parse(fs.readFileSync(0, "utf8"));
const REDRAW_MS = scenario.redraw_ms || 700;
const ADDITIVE = "AttachmentType_Additive";
const REPLACEMENT = "AttachmentType_Replacement";

// ---- time ----

let now = 1000000;
let ids = 0;
const timers = new Map();

const later = function (fn, ms, every) {
    ids += 1;
    timers.set(ids, { fn: fn, at: now + (ms || 0), every: every || 0 });

    return ids;
};

const settle = function () { return new Promise(function (resolve) { setImmediate(resolve); }); };

const runUntil = async function (end) {
    for (;;) {
        await settle();

        let due = null;

        timers.forEach(function (timer, id) { if (timer.at <= end && (!due || timer.at < due.timer.at)) { due = { id: id, timer: timer }; } });

        if (!due) { now = end; return; }

        now = Math.max(now, due.timer.at);

        if (due.timer.every) { due.timer.at = now + due.timer.every; } else { timers.delete(due.id); }

        due.timer.fn();
    }
};

// ---- page ----

class Node {
    constructor() { this.style = {}; this.children = []; this.text = ""; this.clicks = []; }

    appendChild(node) { this.children.push(node); return node; }

    addEventListener(type, fn) { if (type === "click") { this.clicks.push(fn); } }

    remove() { this.gone = true; }

    set innerHTML(ignore) { this.children = []; }

    set textContent(text) { this.text = text; }

    get textContent() { return this.text + this.children.map(function (n) { return n.textContent; }).join("\n"); }
}

const page = { refreshed: 0, dirty: 0, updatePartStatus: function () { page.refreshed += 1; }, markDirty: function () { page.dirty += 1; } };

const body = new Node();
const logs = [];

// ---- the game ----

const game = { busyUntil: 0, dropped: 0, requests: [] };

const all = (scenario.parts || []).map(function (part) {
    return Object.assign({
        kits: [], attachment_bone: "", attachment_type: ADDITIVE, not_allowed_part_paths: [], is_forced: false, is_installed: false,
        part_type: "CarPartType_Exterior_RearSpoiler", original_part_path: part.path
    }, part);
});

const partItem = function (part) {
    return Object.assign({}, part, { item: { key: part.path, description: part.name }, __Type: "CarCustomizationPartItem" });
};

const answerLists = function () { return { response: "OK", oem_parts: all.filter(function (p) { return p.oem; }).map(partItem), aftermarket_parts: all.filter(function (p) { return !p.oem; }).map(partItem) }; };

const ask = function (what, act) {
    game.requests.push(what);

    if (scenario.silent || now < game.busyUntil) { game.dropped += 1; return new Promise(function () { /* never */ }); }

    game.busyUntil = now + REDRAW_MS;

    return new Promise(function (resolve, reject) { act(resolve, reject); });
};

const listItem = function (part) {
    return Object.assign(partItem(part), { part_path: part.path, key: part.path, description: part.kits[0] || part.name, part_market: part.oem ? "oem" : "aftermarket" });
};

const shop = { FinalCar: answerLists(), Parts: { list: [] }, Rims: { list: [] } };
const kits = new Set();

all.forEach(function (part) {
    if (part.kits[0] && kits.has(part.kits[0])) { return; }

    if (part.kits[0]) { kits.add(part.kits[0]); }

    shop.Parts.list.push(listItem(part));
});

(scenario.rims || []).forEach(function (rim) {
    shop.Rims.list.push({
        part_path: rim.path, description: rim.path, part_market: "oem", is_installed: Boolean(rim.is_installed),
        designs: rim.designs.map(function (key, i) { return { item: { key: key }, is_installed: Boolean(rim.is_installed) && i === 0 }; })
    });
});

Object.defineProperty(shop, "installedRim", { get: function () { return shop.Rims.list.find(function (rim) { return rim.is_installed; }); } });

shop.togglePart = function (path, on) {
    const item = shop.Parts.list.find(function (one) { return one.part_path === path; });

    if (!item) { return Promise.reject("Not found"); }

    if (item.is_installed === on) { return Promise.resolve("Same state"); }

    return ask("toggle " + item.description, function (resolve, reject) {
        const part = all.find(function (one) { return one.path === path; });

        if ((scenario.refused || []).indexOf(path) >= 0) { reject({ response: "IS_READONLY" }); return; }

        const state = !part.is_installed;

        all.forEach(function (one) {
            if (one === part || (part.kits[0] && one.kits[0] === part.kits[0])) { one.is_installed = state; return; }

            if (state && ((part.attachment_type === REPLACEMENT && part.attachment_bone && one.attachment_bone === part.attachment_bone)
                || part.not_allowed_part_paths.indexOf(one.path) >= 0)) { one.is_installed = false; }
        });
        item.is_installed = on;
        resolve(scenario.no_lists ? { response: "OK" } : answerLists());
    });
};

shop.installRim = function (target, design) {
    if (design) { throw new Error("the design must be asked for on its own"); }

    return ask("rim", function (resolve) {
        shop.Rims.list.forEach(function (rim) { rim.is_installed = rim === target; });
        target.designs.forEach(function (one, i) { one.is_installed = i === 0; });
        resolve();
    });
};

shop.setRimDesign = function (design) {
    return ask("design", function (resolve) {
        shop.installedRim.designs.forEach(function (one) { one.is_installed = one === design; });
        resolve();
    });
};

shop.refreshMaterials = function () { return Promise.resolve(); };

// ---- run ----

let attached = null;

const buttons = (scenario.list || []).map(function (car) {
    const title = new Node();

    title.textContent = car.display_name;

    return { message: car, title: title, querySelector: function () { return title; } };
});

const context = {
    console: { log: function () { logs.push(Array.prototype.join.call(arguments, " ")); } },
    JSON: JSON, Promise: Promise, Date: { now: function () { return now; } },
    document: { body: body, createElement: function () { return new Node(); }, querySelector: function (tag) { return tag === "ks-page-paintshop" ? page : null; }, querySelectorAll: function () { return buttons; } },
    ACEUIAppLoader: {
        app: function () {
            return { base: "mock/", log: function (text) { logs.push("[KS Workshop] " + text); }, mount: function (attach) { attached = attach; } };
        }
    },
    XMLHttpRequest: function () {
        this.open = function (how, url) { this.url = url; };
        this.send = function () {
            const request = this;

            if (now % 250 >= 40) { logs.push("READ OUTSIDE THE SAFE WINDOW at " + now % 250); }

            later(function () { request.responseText = JSON.stringify({ v: 1, builds: scenario.build ? [scenario.build] : [], cars: scenario.cars }); request.onload(); }, 5);
        };
    }
};

context.window = context;
context.setTimeout = function (fn, ms) { return later(fn, ms); };
context.clearTimeout = function (id) { timers.delete(id); };
context.setInterval = function (fn, ms) { return later(fn, ms, ms); };
context.clearInterval = context.clearTimeout;
context.CUSTOMIZATION = shop;
context.CurrentCar = { model: { name: scenario.build ? scenario.build.car : "" } };

(async function () {
    vm.runInNewContext(fs.readFileSync(process.argv[2], "utf8"), context);
    attached();
    await runUntil(now + 5000);

    if (scenario.list) {
        process.stdout.write(JSON.stringify({ logs: logs, titles: buttons.map(function (button) { return button.title.textContent; }) }));

        return;
    }

    const press = function (text) {
        const box = body.children[0].children.find(function (node) { return node.textContent.indexOf(text) >= 0; });

        if (!box) { throw new Error("no button: " + text); }

        box.clicks[0]();
    };

    press("EifelRP builds");
    press(scenario.build.name);
    await runUntil(now + 120000);

    const rim = shop.installedRim;

    process.stdout.write(JSON.stringify({
        logs: logs, dropped: game.dropped, requests: game.requests, refreshed: page.refreshed, dirty: page.dirty,
        fitted: all.filter(function (p) { return p.is_installed; }).map(function (p) { return p.path; }),
        shown: shop.Parts.list.filter(function (p) { return p.is_installed; }).map(function (p) { return p.part_path; }),
        rim: rim ? rim.part_path : "", design: rim ? (rim.designs.find(function (d) { return d.is_installed; }) || { item: {} }).item.key : "",
        panel: body.children[0].textContent
    }));
}()).catch(function (problem) { process.stderr.write(String(problem && problem.stack || problem)); process.exit(1); });
