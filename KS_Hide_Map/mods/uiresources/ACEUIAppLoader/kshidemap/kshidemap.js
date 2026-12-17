/*
 * KS Hide Map -- hides the game's own map on the HUD, to make room for another map.
 * On: the map is hidden. Off (app drawer, Settings > UI APPS, or a hotkey): it is back.
 *
 * The map is made invisible rather than removed: it measures itself when it starts, and one
 * that measured nothing would have no map to show when it is switched back on.
 */
(function () {
    const me = ACEUIAppLoader.app("kshidemap");

    const MAPS = [
        { key: "minimap", tag: "ks-hud-minimap" },
        { key: "trackmap", tag: "ks-hudtrackmap" }
    ];

    const options = ACEUIAppLoader.settings.define("kshidemap", [
        { key: "minimap", type: "toggle", label: "Hide the free roam mini map", value: true },
        { key: "trackmap", type: "toggle", label: "Hide the racing track map", value: false },
        { key: "hotkey", type: "key", label: "Show / hide key", value: "" }
    ]);

    const paint = function (style) {
        style.textContent = MAPS.filter(function (map) {
            return ACEUIAppLoader.settings.get("kshidemap", map.key);
        }).map(function (map) {
            return map.tag + ", " + map.tag + " * { visibility: hidden !important; pointer-events: none !important; }";
        }).join("\n");
    };

    const attach = function () {
        const style = document.createElement("style");

        document.head.appendChild(style);
        paint(style);
        me.log("on, map hidden");

        return {
            style: style,
            unlisten: ACEUIAppLoader.settings.onChange("kshidemap", function () { paint(style); })
        };
    };

    const detach = function (state) {
        state.unlisten();

        if (state.style.parentNode) { state.style.parentNode.removeChild(state.style); }

        me.log("off, map shown");
    };

    me.mount(attach, detach);
    me.toggle(function () { return ACEUIAppLoader.settings.get("kshidemap", "hotkey") || options.hotkey; });
}());
