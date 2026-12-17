/*
 * KS Hide Map -- hides the game's own map on the HUD, to make room for another map.
 * On: the map is hidden. Off (app drawer, Settings > UI APPS, or a hotkey): it is back.
 *
 * The map is made invisible rather than removed: it measures itself when it starts, and one
 * that measured nothing would have no map to show when it is switched back on.
 *
 * EvoNav draws itself inside the game's mini map, so while EvoNav is running the mini map is
 * left alone: hiding it would hide EvoNav.
 */
(function () {
    const me = ACEUIAppLoader.app("kshidemap");

    const MAPS = [
        { key: "minimap", tag: "ks-hud-minimap" },
        { key: "trackmap", tag: "ks-hudtrackmap" }
    ];

    const options = ACEUIAppLoader.settings.define("kshidemap", [
        {
            key: "minimap", type: "toggle", label: "Hide the free roam mini map", value: true,
            hint: "The game's own map in free roam. Hide it when you use another map."
        },
        {
            key: "trackmap", type: "toggle", label: "Hide the racing track map", value: false,
            hint: "The outline of the track with the other cars, during races."
        },
        {
            key: "hotkey", type: "key", label: "Show / hide key", value: "",
            hint: "A key that brings the map back or hides it. Click, then press a key, for example M. Delete removes it."
        }
    ], { width: "26rem", hints: "footer" });

    const EVONAV_CHECK_MS = 500;

    const evoNavRunning = function () {
        return Boolean(window.__evoNavLoaded);
    };

    const paint = function (style) {
        style.textContent = MAPS.filter(function (map) {
            if (map.key === "minimap" && evoNavRunning()) { return false; }

            return ACEUIAppLoader.settings.get("kshidemap", map.key);
        }).map(function (map) {
            return map.tag + ", " + map.tag + " * { visibility: hidden !important; pointer-events: none !important; }";
        }).join("\n");
    };

    const attach = function () {
        const style = document.createElement("style");
        const state = { style: style, unlisten: null, timer: 0 };

        document.head.appendChild(style);
        paint(style);
        me.log("on, map hidden");

        state.unlisten = ACEUIAppLoader.settings.onChange("kshidemap", function () { paint(style); });

        // EvoNav can start after this app does
        state.timer = window.setInterval(function () {
            if (!evoNavRunning()) { return; }

            window.clearInterval(state.timer);
            me.log("EvoNav is using the mini map, so it stays visible");
            paint(style);
        }, EVONAV_CHECK_MS);

        return state;
    };

    const detach = function (state) {
        state.unlisten();
        window.clearInterval(state.timer);

        if (state.style.parentNode) { state.style.parentNode.removeChild(state.style); }

        me.log("off, map shown");
    };

    me.mount(attach, detach);
    me.toggle(function () { return ACEUIAppLoader.settings.get("kshidemap", "hotkey") || options.hotkey; });
}());
