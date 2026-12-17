/*
 * KS Workshop -- fits builds named on the EifelRP phone, inside the game's own paint shop, and
 * shows those names in the game's car lists.
 *
 * Uses the same calls the paint shop's buttons make. Nothing is saved here: the player looks at
 * the result and presses the game's Apply, or leaves without saving.
 *
 * The builds arrive in builds.json beside this script. Replacing a file while the game reads it
 * can crash the game, so reads start only in the first 40 ms of every 250 ms and EifelRP writes
 * around the middle. The other way round, the parts each car can take go to the game's log,
 * which EifelRP reads.
 */
(function () {
    const me = ACEUIAppLoader.app("ksworkshop");

    const READ_EVERY_MS = 1500;
    const LOOK_EVERY_MS = 500;
    const PERIOD_MS = 250;
    const SLOT_MS = 40;
    const LINE_CHARS = 850;
    // While the car is redrawn (about 0.7 s) the game drops every request without an answer.
    const REDRAW_MS = 900;
    const ANSWER_MS = 1500;
    const MAX_ASKS = 5;

    const el = function (parent, css, text) {
        const node = document.createElement("div");

        node.style.cssText = css;

        if (text) { node.textContent = text; }

        parent.appendChild(node);

        return node;
    };

    /** The paint shop's own model, once it holds a car. */
    const shop = function () {
        const found = window.CUSTOMIZATION;

        return found && found.Parts && found.Rims && (found.Parts.list.length || found.Rims.list.length) ? found : null;
    };

    /** "ks_mazda_mx5_na" out of "content\cars\ks_mazda_mx5_na\...". */
    const folderOf = function (path) {
        const bits = String(path || "").split(/[\\/]/);

        return bits.length > 2 && bits[1] === "cars" ? bits[2] : "";
    };

    const currentFolder = function (parts) {
        const model = window.CurrentCar ? window.CurrentCar.model : null;

        if (model && model.name) { return model.name; }

        const first = parts.Rims.list[0] || parts.Parts.list[0];

        return folderOf(first ? first.part_path : "");
    };

    /** EifelRP's own cargo objects are parts too. They are never for sale and no build touches them. */
    const isCargo = function (item) { return /[\\/]eifelrp_cargo_/i.test(item.part_path); };

    // ---- parts list -> log ----

    const row = function (item, kind) {
        return [
            item.part_path,
            String(item.description || ""),
            kind,
            String(item.part_type || ""),
            item.part_market === "oem" ? 1 : 0,
            item.is_installed ? 1 : 0
        ];
    };

    const reportParts = function (state, parts, folder) {
        if (!folder || state.reported === folder) { return; }

        state.reported = folder;

        const rows = parts.Parts.list.filter(function (item) { return !isCargo(item); }).map(function (item) { return row(item, "part"); })
            .concat(parts.Rims.list.map(function (item) { return row(item, "rim"); }));
        const lines = [[]];
        let used = 0;

        // By length, not by count: paths are long, and no line over 982 characters was ever seen in a log.
        rows.forEach(function (one) {
            const size = JSON.stringify(one).length + 1;

            if (used && used + size > LINE_CHARS) { lines.push([]); used = 0; }

            lines[lines.length - 1].push(one);
            used += size;
        });

        lines.forEach(function (some, i) {
            console.log("KSWPARTS " + JSON.stringify({ car: folder, i: i, n: lines.length, rows: some }));
        });

        me.log(folder + ": " + rows.length + " parts and wheels listed");
    };

    // ---- builds.json ----

    const readBuilds = function (state) {
        if (state.reading || state.closed || Date.now() - state.readAt < READ_EVERY_MS) { return; }

        state.reading = true;

        const waitForSlot = function () {
            if (state.closed) { return; }

            const phase = Date.now() % PERIOD_MS;

            if (phase >= SLOT_MS) { window.setTimeout(waitForSlot, PERIOD_MS + 1 - phase); return; }

            const request = new XMLHttpRequest();

            request.open("GET", me.base + "builds.json", true);

            request.onload = function () {
                state.reading = false;
                state.readAt = Date.now();

                try {
                    const data = JSON.parse(request.responseText);

                    if (data && Array.isArray(data.builds)) { state.builds = data.builds; }

                    if (data && Array.isArray(data.cars)) { state.cars = data.cars; }
                } catch (ignore) { /* nothing written yet */ }
            };

            request.onerror = function () { state.reading = false; state.readAt = Date.now(); };
            request.send();
        };

        waitForSlot();
    };

    // ---- names in the car lists ----

    const OWNED = "CarSelectionOwnerShipState_OWNED";

    /**
     * Which of EifelRP's cars a button is, or null when that isn't sure. A saved file can hold an
     * older ID than the page: the game gives a changed car a new one and writes it down only when
     * it saves the car. So the last copy left on both sides is taken to be the same one.
     */
    const knownCar = function (state, all, model) {
        const mine = state.cars.filter(function (car) { return car.car === model.name; });
        const same = all.filter(function (one) { return one.name === model.name; });
        const match = function (car, one) { return car.id === one.car_guid; };
        const sure = find(mine, function (car) { return match(car, model); });

        if (sure) { return sure; }

        const left = mine.filter(function (car) { return !same.some(function (one) { return match(car, one); }); });
        const open = same.filter(function (one) { return !mine.some(function (car) { return match(car, one); }); });

        return left.length === 1 && open.length === 1 ? left[0] : null;
    };

    const nameCars = function (state) {
        const buttons = [];

        each(document.querySelectorAll("ks-page-vehicleselection ks-btnpanel"), function (button) {
            if (button.message && button.message.car_guid && button.message.ownership_state === OWNED) { buttons.push(button); }
        });

        if (!buttons.length) { return; }

        readBuilds(state);

        if (!state.cars) { return; }

        const all = buttons.map(function (button) { return button.message; });
        const shown = [];

        buttons.forEach(function (button) {
            const model = button.message;
            const car = knownCar(state, all, model);
            const name = car ? car.name : "";
            const title = button.querySelector(".model_name"); // filled in only once the button is in view
            const text = model.display_name + (name ? " - " + name : "");

            if (name || !car) { shown.push(model.name + (name ? " = " + name + (car.id === model.car_guid ? "" : " (the only copy left)") : ": which copy is unknown")); }

            if (title && title.textContent && title.textContent !== text) { title.textContent = text; }
        });

        const line = "car names: " + (shown.join(", ") || "none");

        if (state.cars.length && line !== state.named) { state.named = line; me.log(line); }
    };

    // ---- fitting ----

    const REPLACEMENT = "AttachmentType_Replacement";

    const each = function (list, fn) {
        for (let i = 0; list && i < list.length; i += 1) { fn(list[i]); }
    };

    const has = function (list, value) {
        return Boolean(list) && list.indexOf(value) >= 0;
    };

    const find = function (list, test) {
        return list.filter(test)[0] || null;
    };

    /**
     * The list entry for a part. Of a kit the paint shop lists only the first part, while a saved
     * car names them all, so the others are looked up through the kit's name.
     */
    const listed = function (parts, path) {
        const direct = find(parts.Parts.list, function (one) { return one.part_path === path; });

        if (direct) { return direct; }

        const car = parts.FinalCar || {};
        let kit = "";

        each([car.oem_parts, car.aftermarket_parts], function (group) {
            each(group, function (one) {
                if (one.item && one.item.key === path && one.kits && one.kits[0]) { kit = one.kits[0]; }
            });
        });

        return kit ? find(parts.Parts.list, function (one) { return Boolean(one.kits) && one.kits[0] === kit; }) : null;
    };

    /** What the build asks for, in terms of what the paint shop lists now. */
    const wantedFrom = function (parts, build) {
        const wanted = { items: [], missing: [], rim: null, design: null };

        each(build.parts, function (path) {
            const item = listed(parts, path);

            if (!item) { wanted.missing.push(path); } else if (!has(wanted.items, item)) { wanted.items.push(item); }
        });

        if (build.rim) {
            wanted.rim = find(parts.Rims.list, function (one) { return one.part_path === build.rim; });

            if (!wanted.rim) { wanted.missing.push(build.rim); }
        }

        if (wanted.rim && build.design) {
            wanted.design = find(wanted.rim.designs || [], function (one) { return one.item.key === build.design; });

            if (!wanted.design) { wanted.missing.push(build.design); }
        }

        return wanted;
    };

    /** The paint shop's own rule for what makes way when `added` goes on. */
    const makesWay = function (added, item) {
        if (item === added) { return false; }

        return (Boolean(added.attachment_bone) && item.attachment_bone === added.attachment_bone
            && added.attachment_type === REPLACEMENT) || has(added.not_allowed_part_paths, item.original_part_path);
    };

    const leftovers = function (parts, build, wanted) {
        return build.add ? [] : parts.Parts.list.filter(function (item) {
            return item.is_installed && item.is_forced !== true && !isCargo(item) && !has(wanted.items, item);
        });
    };

    /**
     * The next thing to ask for, or null. Worked out again after every answer, because fitting one
     * part can take another off and a request is a switch, not "on" or "off". The order: take off
     * what nothing replaces, wheels, parts, then whatever did not make way by itself.
     */
    const nextStep = function (parts, build, asked) {
        const wanted = wantedFrom(parts, build);
        const due = wanted.items.filter(function (item) { return !item.is_installed; });
        const extra = leftovers(parts, build, wanted);

        const part = function (item, on, limit) {
            const key = (on ? "on " : "off ") + item.part_path;

            return (asked[key] || 0) >= limit ? null : {
                key: key, label: item.description, part: item, on: on,
                run: function () { return parts.togglePart(item.part_path, on); }
            };
        };

        const first = function (items, on, limit) {
            for (let i = 0; i < items.length; i += 1) {
                const step = part(items[i], on, limit);

                if (step) { return step; }
            }

            return null;
        };

        const wheels = function () {
            if (wanted.rim && !wanted.rim.is_installed) {
                // Without the design: the paint shop asks for it too early, while the car is redrawn.
                return asked.rim ? null : { key: "rim", label: "wheels", on: true, run: function () { return parts.installRim(wanted.rim); } };
            }

            if (wanted.design && !wanted.design.is_installed && !asked.design) {
                return { key: "design", label: "wheel color", on: true, run: function () { return parts.setRimDesign(wanted.design); } };
            }

            return null;
        };

        const inTheWay = function (item) { return due.some(function (one) { return makesWay(one, item); }); };

        return first(extra.filter(function (item) { return !inTheWay(item); }), false, 1)
            || wheels()
            || first(due, true, 1)
            || first(extra, false, 1)
            || first(due, true, 2);
    };

    /** After a switch the game sends every part's state; without it, the page's own rule. */
    const takeOver = function (parts, step, answer) {
        const now = {};

        each([answer && answer.oem_parts, answer && answer.aftermarket_parts], function (group) {
            each(group, function (one) { if (one.item) { now[one.item.key] = Boolean(one.is_installed); } });
        });

        const path = step.part.part_path;

        if (now[path] === step.on) {
            parts.Parts.list.forEach(function (item) {
                if (item.part_path in now) { item.is_installed = now[item.part_path]; }
            });

            return;
        }

        if (path in now) { me.log(step.label + ": the game's list says " + (now[path] ? "on" : "off") + ", check the car"); }

        if (step.on) {
            parts.Parts.list.forEach(function (item) { if (makesWay(step.part, item)) { item.is_installed = false; } });
        }
    };

    /**
     * Asks, and asks again while the game stays silent: a request it drops never gets an answer.
     * Of several tries the paint shop settles one and refuses the others, so any yes counts.
     */
    const ask = function (state, run) {
        return new Promise(function (resolve, reject) {
            let tries = 0;
            let open = 0;
            let done = false;
            let timer = 0;

            const end = function (how, value) {
                if (done) { return; }

                done = true;
                window.clearTimeout(timer);
                how(value);
            };

            const send = function () {
                if (done) { return; }

                if (state.closed || tries === MAX_ASKS) { end(reject, { silent: true }); return; }

                tries += 1;
                open += 1;
                timer = window.setTimeout(send, ANSWER_MS);

                let answer;

                try { answer = run(); } catch (problem) { end(reject, problem); return; }

                answer.then(function (value) { end(resolve, value); }, function (problem) {
                    open -= 1;

                    if (problem || !open) { end(reject, problem); }
                });
            };

            send();
        });
    };

    const refreshPage = function (parts, wheels) {
        const page = document.querySelector("ks-page-paintshop");

        try {
            if (wheels && parts.installedRim) {
                parts.refreshMaterials(parts.installedRim).catch(function () { me.log("wheel paint list not refreshed"); });
            }

            page.updatePartStatus("");
            page.markDirty();
        } catch (problem) {
            me.log("could not refresh the page: " + problem);
        }
    };

    /** Everything that still differs from the build, by name. */
    const notDone = function (parts, build) {
        const wanted = wantedFrom(parts, build);
        const left = wanted.items.filter(function (item) { return !item.is_installed; })
            .concat(leftovers(parts, build, wanted)).map(function (item) { return item.description; });

        if (wanted.rim && !wanted.rim.is_installed) {
            left.push("wheels");
        } else if (wanted.design && !wanted.design.is_installed) {
            left.push("wheel color");
        }

        return { left: left, missing: wanted.missing };
    };

    const fit = function (state, build) {
        const start = shop();

        if (!start || state.busy) { return; }

        const folder = currentFolder(start);
        const asked = {};
        let steps = 0;

        if (folder !== build.car) { return; }

        const finish = function (parts, note) {
            const result = parts ? notDone(parts, build) : { left: [], missing: [] };

            state.busy = false;

            if (parts && steps) { refreshPage(parts, asked.rim || asked.design); }

            if (note) {
                state.message = note;
            } else if (result.left.length) {
                state.message = "Not fitted: " + result.left.join(", ") + ". Check the car before saving.";
            } else {
                state.message = build.name + (steps ? " fitted. Press Apply to keep it." : " is already fitted.");
            }

            if (result.missing.length) { state.message += " Not offered for this car: " + result.missing.length + "."; }

            me.log("build done: " + build.name + ", " + steps + " step(s), not fitted: " + (result.left.join(", ") || "none")
                + ", not offered: " + (result.missing.map(function (path) { return path.split(/[\\/]/).pop(); }).join(", ") || "none"));
            state.draw();
        };

        const next = function () {
            const parts = shop();

            if (state.closed) { return; }

            if (!parts || currentFolder(parts) !== folder) { finish(null, "The car changed. Nothing more was fitted."); return; }

            const step = nextStep(parts, build, asked);

            if (!step) { finish(parts, ""); return; }

            const go = function () {
                if (state.closed) { return; }

                steps += 1;
                asked[step.key] = (asked[step.key] || 0) + 1;
                state.message = "Fitting " + build.name + ": " + step.label;
                state.draw();

                const name = "step " + steps + ": " + step.label + (step.on ? " on" : " off");

                ask(state, step.run).then(function (answer) {
                    if (step.part) { takeOver(parts, step, answer); }

                    me.log(name + ", done");
                    next();
                }, function (problem) {
                    if (state.closed) { return; }

                    if (problem && problem.silent) {
                        me.log(name + ", no answer from the game");
                        finish(parts, "The game stopped answering. Check the car before saving.");

                        return;
                    }

                    me.log(name + ", refused: " + (problem && (problem.message || problem.response) || problem || "no reason given"));
                    next();
                });
            };

            if (steps) { window.setTimeout(go, REDRAW_MS); } else { go(); }
        };

        state.busy = true;
        me.log("build start: " + build.name);
        next();
    };

    // ---- panel ----

    const BOX = "position:fixed;top:2.5rem;left:50%;transform:translateX(-50%);z-index:9000;min-width:14rem;max-width:26rem;"
        + "font-family:inherit;color:#fff;background-color:rgba(12,16,22,0.92);border:1px solid rgba(255,255,255,0.22);border-radius:0.4rem;";
    const HEAD = "padding:0.5rem 0.9rem;font-size:0.9rem;font-weight:700;text-align:center;cursor:pointer;";
    const ITEM = "padding:0.5rem 0.9rem;font-size:0.85rem;cursor:pointer;border-top:1px solid rgba(255,255,255,0.12);";
    const NOTE = "padding:0.5rem 0.9rem;font-size:0.78rem;color:#f4c83a;border-top:1px solid rgba(255,255,255,0.12);";

    const draw = function (state) {
        const parts = shop();
        const folder = parts ? currentFolder(parts) : "";
        const mine = state.builds.filter(function (build) { return build.car === folder; });
        const look = JSON.stringify([mine, state.open, state.message, state.busy]);

        if (look === state.drawn) { return; }

        state.drawn = look;
        state.box.innerHTML = "";
        state.box.style.display = mine.length ? "block" : "none";

        if (!mine.length) { return; }

        el(state.box, HEAD, "EifelRP builds (" + mine.length + ")").addEventListener("click", function () {
            state.open = !state.open;
            state.draw();
        });

        if (state.open) {
            mine.forEach(function (build) {
                el(state.box, ITEM, build.name).addEventListener("click", function () { fit(state, build); });
            });
        }

        if (state.message) { el(state.box, NOTE, state.message); }
    };

    const look = function (state) {
        const parts = shop();

        nameCars(state);

        if (!parts || state.busy) { return; }

        const folder = currentFolder(parts);

        if (folder !== state.folder) {
            state.folder = folder;
            state.message = "";
            state.folderAt = Date.now();
        }

        // The page fills its lists over a few frames.
        if (Date.now() - state.folderAt > LOOK_EVERY_MS * 3) { reportParts(state, parts, folder); }

        readBuilds(state);
        state.draw();
    };

    const attach = function () {
        const state = {
            builds: [], cars: null, named: "", open: false, busy: false, closed: false, reading: false, readAt: 0,
            message: "", drawn: "", folder: "", folderAt: 0, reported: "", timer: 0
        };

        state.box = el(document.body, BOX);
        state.box.style.display = "none";
        state.draw = function () { draw(state); };
        state.timer = window.setInterval(function () { look(state); }, LOOK_EVERY_MS);

        return state;
    };

    const detach = function (state) {
        state.closed = true;
        window.clearInterval(state.timer);
        state.box.remove();
    };

    me.mount(attach, detach);
}());
