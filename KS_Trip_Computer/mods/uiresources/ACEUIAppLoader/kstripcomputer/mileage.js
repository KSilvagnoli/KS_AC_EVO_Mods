/*
 * KS Trip Computer -- the cars' mileage. The game shows it in the garage and in car selection, but on the road it
 * gives the HUD 0. So on those pages this notes each car's mileage, and on the road the trip computer reads it back.
 *
 * Kept in the game's own storage, which every page shares and the game saves to disk.
 */
(function () {
    const STORE_KEY = "ksapps.kstripcomputer.mileage";
    const LOOK_MS = 2000;
    const persist = ACEUIAppLoader.persist;
    const log = ACEUIAppLoader.logger ? ACEUIAppLoader.logger("[KS Trip Computer]") : function () {};

    /** One spelling for a car's id, whichever way the game writes it: hex digits only, lower case. */
    const idOf = function (value) {
        return String(value || "").toLowerCase().replace(/[^0-9a-f]/g, "");
    };

    const read = function () {
        const stored = persist && persist.storePresent() ? persist.readStore(STORE_KEY) : null;

        return stored && typeof stored === "object" && stored.cars ? stored : { cars: {} };
    };

    /** The cars this page knows, with their mileage: the one selected, the current one, every one listed. */
    const carsHere = function () {
        const found = [];
        const add = function (model) {
            if (!model || typeof model !== "object") { return; }

            const km = Number(model.total_km);
            const id = idOf(model.car_guid);

            if (id && isFinite(km) && km > 0) { found.push({ id: id, km: km, name: String(model.display_name || model.name || "") }); }
        };
        const current = window.CurrentCar;
        const vehicles = window.VEHICLES;

        add(window.SelectedCar);

        if (current) { add(current.model); }

        if (vehicles && vehicles.guidModelCache) {
            Object.keys(vehicles.guidModelCache).forEach(function (key) { add(vehicles.guidModelCache[key]); });
        }

        if (vehicles && Array.isArray(vehicles.allModels)) { vehicles.allModels.forEach(add); }

        return found;
    };

    const record = function () {
        if (!persist || !persist.storePresent() || !persist.storeLoaded()) { return; }

        const book = read();
        let changed = 0;

        carsHere().forEach(function (car) {
            const was = book.cars[car.id];

            if (was && was.km === car.km) { return; }

            book.cars[car.id] = { km: car.km, name: car.name, at: Date.now() };
            changed += 1;
        });

        if (changed) {
            persist.writeStore(STORE_KEY, book);
            log("noted the mileage of " + changed + " car(s), " + Object.keys(book.cars).length + " in all, for example "
                + carsHere()[0].name + " " + carsHere()[0].km + " km, id " + carsHere()[0].id);
        }
    };

    /** The mileage the garage last showed for any of these ids, in km, or null. */
    const lookup = function (ids) {
        const cars = read().cars;

        for (let i = 0; i < ids.length; i += 1) {
            const one = cars[idOf(ids[i])];

            if (one && one.km > 0) { return { km: one.km, name: one.name, at: one.at }; }
        }

        return null;
    };

    ACEUIAppLoader.shared.register("kstripcomputer.mileage", { lookup: lookup, idOf: idOf, count: function () { return Object.keys(read().cars).length; } });

    if (ACEUIAppLoader.page !== ACEUIAppLoader.HUD_PAGE) {
        window.setInterval(function () { ACEUIAppLoader.safely("[KS Trip Computer] mileage", record); }, LOOK_MS);
    }
}());
