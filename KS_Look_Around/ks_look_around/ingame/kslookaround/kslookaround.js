/*
 * KS Look Around -- the settings of the mod, in the side menu.
 *
 * The game's UI cannot turn the view or talk to other programs. A small program beside the game watches
 * the mouse (see ks_look_around.py). This page only writes the settings to the game's log, which that
 * program reads. Switching this app off in the side menu switches looking around off.
 */
(function () {
    const me = ACEUIAppLoader.app("kslookaround");

    const NAME = "kslookaround";
    const REPORT_AFTER_MS = 250;
    const FIRST_REPORT_MS = 2000;
    /** The game writes its log in blocks of 4 KB, so a short line can wait for minutes. These push it out. */
    const PUSH_LINES = 5;
    const PUSH_LINE = "KSLOOK-PUSH " + new Array(1001).join(".");
    const REPORTED = ["button", "speed", "smooth", "spring", "flip_x", "flip_y"];

    ACEUIAppLoader.settings.define(NAME, [
        {
            key: "how", type: "info", label: "How to",
            text: function () { return "Hold the button and move the mouse. Double-click it to look straight ahead."; },
            hint: "Works in the views from inside the car. Let go and the view stays where it is."
        },
        {
            key: "button", type: "choice", label: "Mouse button", value: "right", options: ["right", "middle", "side", "side2"],
            segmented: true, labels: { right: "Right", middle: "Wheel", side: "Side 1", side2: "Side 2" },
            hint: "The button you hold. Wheel is pressing the scroll wheel. Side 1 and 2 are the thumb buttons, if your mouse has them."
        },
        {
            key: "speed", type: "range", label: "Speed", value: 100, min: 10, max: 300, step: 10, unit: "%", digits: 0,
            hint: "How far the view turns for the same hand movement. At 200% half the movement is enough to look over your shoulder."
        },
        {
            key: "smooth", type: "range", label: "Smoothness", value: 60, min: 0, max: 300, step: 10, unit: "ms", digits: 0,
            hint: "0 follows the mouse exactly. Higher glides after it, like a real head. 150 feels calm on video."
        },
        {
            key: "spring", type: "toggle", label: "Look ahead when I let go", value: false,
            hint: "Off: the view stays where you left it. On: it goes back to the road as soon as you let go of the button."
        },
        {
            key: "flip_x", type: "toggle", label: "Flip left and right", value: false,
            hint: "Turn this on if the view goes left when you move the mouse right."
        },
        {
            key: "flip_y", type: "toggle", label: "Flip up and down", value: false,
            hint: "Turn this on if you want the view to go down when you push the mouse away from you."
        }
    ], { width: "32rem", hints: "footer" });

    const report = function (on) {
        const said = { on: on };

        REPORTED.forEach(function (key) { said[key] = ACEUIAppLoader.settings.get(NAME, key); });
        console.log("KSLOOK " + JSON.stringify(said));

        for (let i = 0; i < PUSH_LINES; i += 1) { console.log(PUSH_LINE); }
    };

    const attach = function () {
        const state = { timer: 0, stop: null };
        const later = function (wait) {
            window.clearTimeout(state.timer);
            state.timer = window.setTimeout(function () { report(true); }, wait);
        };

        state.stop = ACEUIAppLoader.settings.onChange(NAME, function () { later(REPORT_AFTER_MS); });
        later(FIRST_REPORT_MS);

        return state;
    };

    const detach = function (state) {
        window.clearTimeout(state.timer);

        if (typeof state.stop === "function") { state.stop(); }

        report(false);
    };

    me.mount(attach, detach);
}());
