/*
 * KS Garage Probe -- does the game answer part requests in free roam? A test, not a feature.
 *
 * Adds one button to the free roam garage. Nothing happens until it is pressed. Then, once in the
 * garage and once more while driving, it asks the game for the current car's parts, takes one
 * part off and puts it back, and logs every answer (or the silence) after the word KSGPROBE.
 * It never asks the game to save the car, and never asks for the paint shop.
 *
 * The expected result is silence: the game's code only listens to these requests while its paint
 * shop is loaded. See research/free_roam_customizing.md.
 */
(function () {
    const me = ACEUIAppLoader.app("ksgarageprobe");

    const ANSWER_MS = 4000;
    const REDRAW_MS = 3000;
    const DRIVE_WAIT_MS = 20000;
    const ASK_VALID_MS = 15 * 60 * 1000;
    const ARMED = "askWhileDriving";
    const OK = "CarCustomizationCommandsResponse_OK";
    // Fitted to the MX-5 already, and it is the game's own part. Only used when no list arrives.
    const MX5 = "ks_mazda_mx5_na";
    const MX5_PART = "content\\cars\\ks_mazda_mx5_na\\presets\\parts\\mx5_rs_lip.compatiblepart";

    let running = false;

    const say = function (text) { console.log("KSGPROBE " + text); };

    const wait = function (ms) {
        return new Promise(function (resolve) { window.setTimeout(resolve, ms); });
    };

    /** One request. Gives the answer, or null when the game stays silent. */
    const ask = function (where, name, payload) {
        return new Promise(function (resolve) {
            const asked = Date.now();
            let done = false;

            const end = function (answer, text) {
                if (done) { return; }

                done = true;
                say(where + ": " + name + " -> " + text);
                resolve(answer);
            };

            window.setTimeout(function () { end(null, "NO ANSWER in " + ANSWER_MS + " ms"); }, ANSWER_MS);

            try {
                window.ksUI.request("CarCustomization", name, function (answer) {
                    end(answer || {}, "ANSWER " + (answer && answer.response) + " after " + (Date.now() - asked) + " ms");
                }, payload);
            } catch (problem) {
                end(null, "could not ask: " + problem);
            }
        });
    };

    const partsOf = function (answer) {
        const all = [];

        [answer && answer.oem_parts, answer && answer.aftermarket_parts].forEach(function (group) {
            for (let i = 0; group && i < group.length; i += 1) { all.push(group[i]); }
        });

        return all;
    };

    const stateOf = function (answer, key) {
        const found = partsOf(answer).filter(function (part) { return part.item && part.item.key === key; })[0];

        return found ? (found.is_installed ? "fitted" : "not fitted") : "not in the answer";
    };

    /** A plain fitted part on the outside: off and on again is easy to see and leaves nothing behind. */
    const choosePart = function (answer, car) {
        const good = partsOf(answer).filter(function (part) {
            return part.item && part.is_installed && part.is_forced !== true && !(part.kits && part.kits.length)
                && String(part.part_type).indexOf("Exterior") >= 0;
        })[0];

        return good ? good.item.key : car === MX5 ? MX5_PART : "";
    };

    const putBack = async function (where, key) {
        for (let i = 0; i < 3; i += 1) {
            const answer = await ask(where, "TogglePart", { key: key });

            if (answer && answer.response === OK && stateOf(answer, key) !== "not fitted") { return true; }

            await wait(REDRAW_MS);
        }

        return false;
    };

    const currentCar = async function (where) {
        try {
            // Known to work in the garage, so it shows that the probe itself can ask and hear.
            await Promise.race([window.VEHICLES.getCurrent(), wait(ANSWER_MS)]);
        } catch (problem) {
            say(where + ": asking for the current car failed: " + problem);
        }

        const model = window.CurrentCar && window.CurrentCar.model;

        say(where + ": the current car is " + (model ? model.name : "unknown"));

        return model ? model.name : "";
    };

    const run = async function (where, tell, knownCar) {
        if (running) { return; }

        running = true;
        say(where + ": start");
        tell("Parts test running. Watch the car.");

        const car = knownCar || await currentCar(where);

        if (!knownCar) { me.remember(ARMED, { at: Date.now(), car: car }); }

        const list = await ask(where, "LoadFinalCar", { key: "", is_original: false });
        const key = choosePart(list, car);

        if (list) { say(where + ": " + partsOf(list).length + " parts in the list"); }

        if (!key) {
            say(where + ": no part to try on this car");
        } else {
            say(where + ": trying " + key.split("\\").pop());

            const off = await ask(where, "TogglePart", { key: key });

            if (off && off.response === OK) {
                say(where + ": the part is now " + stateOf(off, key) + ", putting it back in " + REDRAW_MS + " ms");
                await wait(REDRAW_MS);
                say(where + ": " + (await putBack(where, key) ? "the part is back" : "THE PART IS NOT BACK. Nothing was saved: choose the car again"));
            }
        }

        say(where + ": end");
        tell("Parts test done. The answers are in the log.");
        running = false;
    };

    const box = function () {
        const node = document.createElement("div");

        node.style.cssText = "position:fixed;bottom:6rem;left:50%;transform:translateX(-50%);z-index:9000;padding:0.5rem 1rem;"
            + "font-size:1rem;color:#fff;background-color:rgba(12,16,22,0.92);border-radius:0.4rem;";
        node.style.display = "none";
        document.body.appendChild(node);

        return node;
    };

    const attach = function () {
        const state = { box: box(), timers: [], off: null };

        const tell = function (text) {
            state.box.textContent = text;
            state.box.style.display = "block";
            state.timers.push(window.setTimeout(function () { state.box.style.display = "none"; }, 8000));
        };

        if (/hud\.html/.test(window.location.href)) {
            const armed = me.recall(ARMED, null);

            if (armed && armed.car && Date.now() - armed.at < ASK_VALID_MS) {
                state.timers.push(window.setTimeout(function () {
                    me.remember(ARMED, null);
                    run("driving", tell, armed.car);
                }, DRIVE_WAIT_MS));
            }

            return state;
        }

        state.off = ACEUIAppLoader.pages.after("ks-page-garage-freeroam", "onTemplateLoaded", function (page) {
            const anchor = page.querySelector("#btnRepairVehicle");

            if (!anchor) { say("garage: no place found for the button"); return undefined; }

            const button = ACEUIAppLoader.pages.button({
                label: "PARTS TEST (EIFELRP)", owner: "ksgarageprobe",
                onPress: function () { run("garage", tell); }
            });

            anchor.parentNode.insertBefore(button, anchor.nextSibling);
            say("garage: button added");

            return function () { button.remove(); };
        }, { owner: "ksgarageprobe" });

        return state;
    };

    const detach = function (state) {
        state.timers.forEach(function (id) { window.clearTimeout(id); });

        if (state.off) { state.off(); }

        state.box.remove();
    };

    me.mount(attach, detach);
}());
