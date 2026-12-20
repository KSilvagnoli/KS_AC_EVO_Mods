/*
 * Per car: where the app sits and how it looks, kept for each car you drive.
 *
 * Get in a car with nothing saved and the app stays as it was in the last car. Move it or change
 * its look and that becomes this car's own. Get in a car that has its own and it comes back.
 * The same file is in KS HUD, KS Dash Lights and KS Trip Computer; only SHARED differs.
 *
 * make({ me, name, keys, root, panel, others }): `root` and `panel()` (the handle me.panel returned) are the app's
 * own window; `others` lists any more it has, as { key, root, panel() } where panel() returns the panel itself.
 */
(function () {
    const SHARED = "kstripcomputer.percar";

    const SETTLE_MS = 1500;         // the panel puts itself where it was first; ours comes after
    const STORE_WAIT_MS = 10000;    // the game's own storage can take a moment to load
    const SAVE_AFTER_MS = 800;      // a slider sends many changes: write once it stops

    const make = function (opts) {
        const settings = ACEUIAppLoader.settings;
        const persist = ACEUIAppLoader.persist;
        const storeKey = "ksapps." + opts.name + ".cars";
        const state = { book: null, car: "", applying: false, dirtyAt: 0, startedAt: Date.now() };

        const on = function () { return settings.get(opts.name, "per_car") !== false; };

        const storeReady = function (at) {
            return !persist || !persist.storePresent() || persist.storeLoaded() || at - state.startedAt > STORE_WAIT_MS;
        };

        const load = function () {
            const stored = persist ? persist.readStore(storeKey) : null;
            const book = stored && typeof stored === "object" ? stored : opts.me.recall("cars", null);

            state.book = book && typeof book === "object" && book.cars && typeof book.cars === "object" ? book : { cars: {} };
        };

        const write = function () {
            state.dirtyAt = 0;
            opts.me.remember("cars", state.book);

            if (persist) { persist.writeStore(storeKey, state.book); }
        };

        /** Every window of the app: its own, and any more it has. */
        const places = [{ key: "main", root: opts.root, panel: function () { const handle = opts.panel(); return handle && handle.panel; } }]
            .concat(opts.others || []);

        const parentBox = function (root) {
            const parent = root.parentElement;

            return parent ? parent.getBoundingClientRect() : null;
        };

        /** Where a window is, as shares of the screen, the way the panel keeps it. */
        const where = function (root) {
            const parent = parentBox(root);
            const box = root.getBoundingClientRect();

            if (!parent || parent.width <= 0 || parent.height <= 0) { return null; }

            return { fx: (box.left - parent.left) / parent.width, fy: (box.top - parent.top) / parent.height };
        };

        /** The name of the car, for the log: free roam knows it. */
        const nameOf = function () {
            const roam = window.ModelUIFreeRoamState;
            const cars = roam && roam.cars_on_freeroam;
            const mine = cars && typeof cars.filter === "function" ? cars.filter(function (one) { return one && one.is_player; })[0] : null;

            return mine ? String((mine.car_brand || "") + " " + (mine.car_name || "")).trim() : "";
        };

        /** This car keeps what it looks like now; `which` window just moved to `pos`. */
        const keep = function (which, pos) {
            const old = state.book.cars[state.car] || {};
            const values = {};
            const spots = {};

            opts.keys.forEach(function (key) { values[key] = settings.get(opts.name, key); });
            places.forEach(function (place) {
                const was = place.key === "main" ? old.pos : (old.places || {})[place.key];

                spots[place.key] = (place.key === which && pos) || where(place.root) || was || null;
            });
            state.book.cars[state.car] = { name: nameOf() || old.name || "", values: values, pos: spots.main, places: spots };
            state.dirtyAt = Date.now();
        };

        const apply = function (saved) {
            state.applying = true;

            try {
                opts.keys.forEach(function (key) {
                    if (saved.values && Object.prototype.hasOwnProperty.call(saved.values, key)) { settings.set(opts.name, key, saved.values[key]); }
                });

                places.forEach(function (place) {
                    const pos = place.key === "main" ? saved.pos : (saved.places || {})[place.key];
                    const panel = place.panel();
                    const parent = parentBox(place.root);

                    if (!pos || !panel || !parent || parent.width <= 0) { return; }

                    ACEUIAppLoader.panel.moveTo(panel, parent.left + pos.fx * parent.width, parent.top + pos.fy * parent.height);
                    ACEUIAppLoader.panel.savePosition(panel, true);
                });
            } finally {
                state.applying = false;
            }
        };

        return {
            /** Every sample with your car: notices a new car, and writes what changed. */
            tick: function (car, at) {
                if (!on() || at - state.startedAt < SETTLE_MS || !storeReady(at)) { return; }

                if (!state.book) { load(); }

                const id = String(car.player_car_id || "");

                if (id && id !== state.car) {
                    const saved = state.book.cars[id];

                    state.car = id;

                    if (saved) {
                        apply(saved);
                        opts.me.log("this car's own layout" + (saved.name ? " (" + saved.name + ")" : ""));
                    } else {
                        opts.me.log("a car with no layout of its own: the last one stays until you change it");
                    }
                }

                if (state.dirtyAt && at - state.dirtyAt > SAVE_AFTER_MS) { write(); }
            },
            /** A setting changed: when it's one of the look, it's now this car's. */
            changed: function (key) {
                if (state.applying || !state.car || !state.book || !on() || opts.keys.indexOf(key) < 0) { return; }

                keep("", null);
            },
            /** The player dragged a window: the app's own, or the one named `which`. */
            moved: function (pos, which) {
                if (state.applying || !state.car || !state.book || !on()) { return; }

                keep(which || "main", pos && typeof pos.fx === "number" ? { fx: pos.fx, fy: pos.fy } : null);
            },
            /** Back to sharing the layout of the last car. */
            forget: function () {
                if (!state.book || !state.car || !state.book.cars[state.car]) { return false; }

                delete state.book.cars[state.car];
                write();

                return true;
            },
            stop: function () {
                if (state.dirtyAt) { write(); }
            }
        };
    };

    ACEUIAppLoader.shared.register(SHARED, { make: make });
}());
