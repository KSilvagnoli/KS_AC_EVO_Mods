/*
 * KS Workshop -- fits builds named on the EifelRP phone, inside the game's own paint shop.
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
    const ROWS_PER_LINE = 8;
    const STEP_TIMEOUT_MS = 6000;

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

        const rows = parts.Parts.list.map(function (item) { return row(item, "part"); })
            .concat(parts.Rims.list.map(function (item) { return row(item, "rim"); }));
        const lines = Math.ceil(rows.length / ROWS_PER_LINE);

        for (let i = 0; i < lines; i += 1) {
            console.log("KSWPARTS " + JSON.stringify({
                car: folder, i: i, n: lines, rows: rows.slice(i * ROWS_PER_LINE, (i + 1) * ROWS_PER_LINE)
            }));
        }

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
                } catch (ignore) { /* nothing written yet */ }
            };

            request.onerror = function () { state.reading = false; state.readAt = Date.now(); };
            request.send();
        };

        waitForSlot();
    };

    // ---- fitting ----

    /** The steps from the car on screen to the build: take off, put on, then the wheels. */
    const plan = function (parts, build) {
        const wanted = build.parts || [];
        const steps = [];
        const missing = [];

        parts.Parts.list.forEach(function (item) {
            if (!build.add && item.is_installed && wanted.indexOf(item.part_path) < 0) {
                steps.push({ label: item.description, run: function () { return parts.togglePart(item.part_path, false); } });
            }
        });

        wanted.forEach(function (path) {
            const item = parts.Parts.list.filter(function (one) { return one.part_path === path; })[0];

            if (!item) { missing.push(path); return; }

            if (!item.is_installed) {
                steps.push({ label: item.description, run: function () { return parts.togglePart(path, true); } });
            }
        });

        const rim = build.rim ? parts.Rims.list.filter(function (one) { return one.part_path === build.rim; })[0] : null;

        if (rim && !rim.is_installed) {
            steps.push({ label: "wheels", run: function () { return parts.installRim(rim, build.design || undefined); } });
        }

        return { steps: steps, missing: missing };
    };

    const withTimeout = function (promise) {
        return Promise.race([promise, new Promise(function (resolve, reject) {
            window.setTimeout(function () { reject(new Error("no answer from the game")); }, STEP_TIMEOUT_MS);
        })]);
    };

    const refreshPage = function () {
        const page = document.querySelector("ks-page-paintshop");

        try {
            page.updatePartStatus("");
            page.markDirty();
        } catch (problem) {
            me.log("could not refresh the page: " + problem);
        }
    };

    const fit = function (state, build) {
        const parts = shop();

        if (!parts || state.busy) { return; }

        const todo = plan(parts, build);
        const failed = [];

        if (!todo.steps.length) { state.message = build.name + " is already fitted."; state.draw(); return; }

        state.busy = true;

        const next = function (index) {
            if (state.closed) { return; }

            if (index < todo.steps.length) {
                const step = todo.steps[index];

                state.message = "Fitting " + build.name + " (" + (index + 1) + " of " + todo.steps.length + ")";
                state.draw();

                withTimeout(step.run()).catch(function (problem) {
                    failed.push(step.label);
                    me.log(step.label + " failed: " + (problem && (problem.message || problem.response) || "refused"));
                }).then(function () { next(index + 1); });

                return;
            }

            state.busy = false;
            refreshPage();
            state.message = failed.length ? "Not fitted: " + failed.join(", ") + ". Check the car before saving."
                : build.name + " fitted. Press Apply to keep it.";
            me.log(build.name + ": " + todo.steps.length + " step(s), " + failed.length + " failed, "
                + todo.missing.length + " not in the list");
            state.draw();
        };

        next(0);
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
            builds: [], open: false, busy: false, closed: false, reading: false, readAt: 0,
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
