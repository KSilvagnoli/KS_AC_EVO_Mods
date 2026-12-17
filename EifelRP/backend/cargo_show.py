"""
EifelRP — shows the job's cargo in the car, in the game, at the press of LOAD CARGO. Single player free roam only.

One fitted car part holds every object (cargo_layout.py). The KS Cargo app in the game (`ingame/kscargo`)
has the button, and shows or hides the part with a switch of the car. Which object comes up follows
the game's "Optional Animation" keys, one step further with each press. Nothing in the game tells
which one is up, so this file counts. Only loading the car starts it over, not a teleport or the
garage (research/cargo_without_swap.md).

The app reads what to do from one small file in its folder; see `ingame_nav` for why writing is timed.
It answers with lines in the game's log. An object is only picked while the cargo is hidden and the car
stands still, and only shown when the count says it is the right one. A job never waits for any of this.
"""

from __future__ import annotations

from collections.abc import Callable
import json
import math
from pathlib import Path
import re
import struct
import threading
import time
from typing import Any

from backend import cargo_key, ingame_nav
from backend.car_files import Archive, Message
from backend.cargo_items import LOADS
from backend.cargo_layout import LAYOUT_ID, MENU_NAMES, PART, layout, position, presses, stops
from backend.contracts import STOP_MIN_RADIUS_M
from backend.ingame_workshop import GAME
from backend.real_weight import STILL_KMH
from backend.telemetry import is_eifel_free_roam
from backend.visible_cargo import CARS, PART_END, PART_PREFIX, carries, object_key

APP_DIR = GAME / "mods" / "uiresources" / "ACEUIAppLoader" / "kscargo"
SWITCH = GAME / "Video" / "ACEUIAppLoader-kscargo.settingspreset"
FILE_NAME = "cargo.json"
FILE_SIZE = 512
REPEAT_SEC = 5.0  # the app calls a message old after 20
LOOK_SEC = 2.0
QUICK_SEC = 0.1  # the log, while the player may press the button
READ_SEC = 0.6  # by now the app has read the last message
HIDDEN_SEC = 0.4  # the part needs a quarter of a second to go down
SETTLE_SEC = 0.3  # and as long to the next object after a press
FRESH_SEC = 0.5  # a frame older than this says nothing about now
MOST = 60  # presses in one go, far more than any load needs
LOG_LINE = re.compile(rb"^\[([^\]]+)\] \[\w+\] \[\w+\] (?:Loaded car (\S+) \((\w+)\)|KSCARGO (ready|on|off|press|not ready)\b ?(.*?))\s*$", re.M)

Position = tuple[int, ...]


def layouts_in(package: Path) -> dict[str, str]:
    """Car folder -> the layout its one part was made with."""
    archive, out = Archive(package), {}
    for path in archive.files:
        if path.endswith(f"\\{PART_PREFIX}{PART}{PART_END}"):
            out[path.split("\\")[2]] = Message(archive.read(path[:-len(PART_END)] + ".carpart")).text(105).removeprefix("EifelRP").strip()
    return out


class CargoShow:
    part = PART

    def __init__(self, cargo: Any, session: Any, visible: Any, workshop: Any, app_dir: Path = APP_DIR, switch: Path = SWITCH,
                 keys_file: Path = cargo_key.KEYS_FILE, press: Callable[[int], None] = cargo_key.press,
                 in_front: Callable[[], bool] = cargo_key.game_in_front) -> None:
        self.cargo = cargo
        self.session = session  # RealWeight's SessionLog
        self.visible = visible
        self.workshop = workshop
        self.app_dir, self.switch, self.keys_file = app_dir, switch, keys_file
        self._press, self._in_front = press, in_front
        session.on_lines = self._read_log

        # What lies in the car: {"job", "at": wanted position or None, "kg", "dropoff", "loaded": it was shown, "leaving"}
        self.load: dict[str, Any] | None = cargo.db.get_meta_json("cargo_show")
        # {"log": the game's log, "cars": {car id: {"model", "folder", "since": when it was loaded, "at": position or None, "lost"}}}
        self.count: dict[str, Any] = cargo.db.get_meta_json("cargo_count") or {"log": "", "cars": {}}
        self._saved = json.dumps([self.load, self.count])
        self.page: dict[str, Any] | None = None  # what the app said last: {"car", "on", "since"}. None: not ready
        self.taken_out = ""  # the job whose load was taken out with the button, up to its end
        self.problem = "idle"
        self.button = ""
        self.keys: dict[int, tuple[int, str]] = {}
        self._steps = 0  # 1: "Next object" still to do
        self._blocked = False  # Windows refused a key press
        self._spot: tuple[float, float] | None = None
        self._driving, self._may_press, self._frame_at = False, False, 0.0
        self._pressing, self._last_press = False, 0.0
        self._next_look = self._next_log = 0.0
        self._installed = False
        self._layouts: dict[str, tuple[Any, dict[str, str]]] = {}
        self._keys_stamp: Any = None
        self._lock, self._sending = threading.Lock(), False
        self._message: dict[str, Any] = {}
        self._sent: dict[str, Any] = {}
        self._sent_at = 0.0
        self._seen: Any = None
        self.watch = cargo_key.KeyWatch(self._player_pressed)

    # --- The log ---
    def _read_log(self, name: str, lines: bytes, first: bool) -> None:
        """New lines of the game's log. `first`: from before EifelRP was opened, so nobody watched the keys."""
        saved = dict(self.count["cars"]) if self.count["log"] == name else {}
        if self.count["log"] != name:
            self.count, self.page = {"log": name, "cars": {}}, None
        for at, car, model, what, rest in LOG_LINE.findall(lines):
            since, words = at.decode("ascii", "replace"), rest.decode("ascii", "replace").split()
            if car:
                self.page = None  # the app says "ready" again in the new car
                catalog = next((c for c in CARS if carries(model.decode(), c)), "")
                if not stops(catalog):
                    continue
                car_id = car.decode().replace("-", "")
                known = saved.get(car_id) if first else None
                if not known or known["since"] != since:
                    known = {"model": catalog, "folder": model.decode(), "since": since, "at": None if first else [0] * len(stops(catalog)), "lost": False}
                self.count["cars"][car_id] = known
            elif what == b"not ready":
                self.page = None
            elif what == b"press":
                if not first:
                    self._button_pressed(words)
            elif words:
                on = what == b"on" or (what == b"ready" and words[-1] == "on")
                self.page = {"car": words[0].replace("-", ""), "on": on, "since": time.monotonic()}

    def _button_pressed(self, words: list[str]) -> None:
        job = self._job()
        if len(words) < 2 or words[0] != self.button or not self.page or words[1].replace("-", "") != self.page["car"]:
            return
        if words[0] == "load":
            self.load = {"job": str(job["id"]), "at": None, "kg": 0.0, "dropoff": {}, "loaded": False, "leaving": False}
            self._follow_job()
        else:
            self.taken_out, self.load = self.load["job"], None
        self.button = ""

    # --- The count ---
    @property
    def car(self) -> dict[str, Any] | None:
        """The count for the car the player is in."""
        return self.count["cars"].get(self.page["car"]) if self.page else None

    @staticmethod
    def _further(car: dict[str, Any], number: int) -> None:
        if car["at"] is not None and number <= len(car["at"]):
            car["at"] = [(n + 1) % most if key == number else n for key, (n, most) in enumerate(zip(car["at"], stops(car["model"])), 1)]

    def _player_pressed(self, number: int) -> None:
        """From KeyWatch: one of the keys went down. Our own presses are counted where they are made."""
        car = self.car
        if car and not self._pressing and self._driving and self._in_front():
            self._last_press = time.monotonic()
            self._further(car, number)

    def need(self) -> dict[int, int]:
        """Presses still to make: {number of the animation: times}."""
        car = self.car
        if not car:
            return {}
        most = stops(car["model"])
        if car["at"] is None:
            if not self._steps:
                return {}
            walked, out = car.get("walked", 0) + 1, {}
            for key in range(len(most), 0, -1):  # like the wheels of a counter, so every object comes by
                out[key] = 1
                if walked % most[key - 1]:
                    break
                walked //= most[key - 1]
            return out
        wanted = self.load["at"] if self.load and not self.load["leaving"] else None
        return presses(car["model"], tuple(car["at"]), tuple(wanted)) if wanted else {}

    # --- The job ---
    def _job(self) -> dict[str, Any] | None:
        return self.cargo.jobs.active if self.cargo.jobs is not None else None

    def wanted(self, job: dict[str, Any] | None) -> Position | None:
        """Where this job's load is in our part. None: there is no object for it."""
        place = self.cargo.placement(job) if job else None
        return position(place["car"], object_key(job), {p["zone"]: p["pieces"] for p in place["places"]}) if place else None

    def _near(self, stop: dict[str, Any] | None) -> bool:
        if not stop or self._spot is None:
            return False
        return math.dist(self._spot, (float(stop["x"]), float(stop["z"]))) <= max(float(stop.get("radius_m") or 0.0), STOP_MIN_RADIUS_M)

    def _aboard(self, job: dict[str, Any] | None) -> bool:
        return bool(job) and job.get("stage") == "to_dropoff" and self.wanted(job) is not None

    def _follow_job(self) -> None:
        job, load = self._job(), self.load
        if job is None or str(job["id"]) != self.taken_out or not self._near(job["dropoff"]):
            self.taken_out = ""
        if not load:
            return
        if job and str(job["id"]) == load["job"]:
            at, stop = self.wanted(job), job["dropoff"]
            load.update(at=list(at) if at else None, kg=self.cargo.job_kg(job), dropoff={k: stop.get(k) for k in ("x", "z", "radius_m")})
        elif not load["loaded"]:
            self.load = None
        elif self._spot is not None and not self._near(load["dropoff"]):
            load["leaving"] = True  # driven off with it, or the job was cancelled: out at the next stop
        if load["leaving"] and (self.problem or not self.page or not self.page["on"]):
            self.load = None

    def weight_kg(self) -> float | None:
        """What the car should weigh more, so object and weight come and go together. None: go by the job."""
        if self.problem:
            return None
        if self.load and self.load["loaded"]:
            return self.load["kg"]
        job = self._job()
        if self._aboard(job) and (self._near(job["pickup"]) or str(job["id"]) == self.taken_out):
            return 0.0
        return None

    # --- Is everything there? ---
    def _look(self) -> None:
        self._installed = self.app_dir.is_dir() and self.switch.is_file()
        read = {}
        for name in self.visible.packages:
            try:
                info = (self.visible.mods / name).stat()
                stamp, known = (info.st_size, info.st_mtime_ns), self._layouts.get(name)
                read[name] = known if known and known[0] == stamp else (stamp, layouts_in(self.visible.mods / name))
            except (OSError, ValueError, LookupError, struct.error):
                continue
        self._layouts = read
        try:
            stamp = self.keys_file.stat().st_mtime_ns
            if stamp != self._keys_stamp:
                self.keys, self._keys_stamp = cargo_key.bound_keys(self.keys_file.read_bytes()), stamp
        except (OSError, ValueError, LookupError):
            self.keys, self._keys_stamp = {}, None

    def _key_trouble(self, car: str) -> dict[str, Any]:
        """What to change in the game's controls: {"missing": [numbers], "bad": [[number, why]], "free": number or None}."""
        count = len(stops(car))
        return {
            "missing": [n for n in range(1, count + 1) if n not in self.keys],
            "bad": [[n, self.keys[n][1]] for n in range(1, count + 1) if n in self.keys and self.keys[n][1]],
            "free": count + 1 if count + 1 in self.keys else None,  # this one would take the switch away
        }

    def _find_problem(self, frame: dict[str, Any]) -> str:
        car = self.cargo.car_id()
        if not self.visible.on or not stops(car):
            return "off"
        if not self._installed:
            return "no_app"
        made_with = [(folder, made) for _, found in self._layouts.values() for folder, made in found.items() if carries(folder, car)]
        if not made_with:
            return "off"
        folders = {folder for folder, made in made_with if made == LAYOUT_ID}
        if not folders:
            return "old"
        if any(self._key_trouble(car).values()):
            return "bind"
        part = f"{PART_PREFIX}{PART}{PART_END}".encode()
        if not any(saved["folder"] in folders and part in saved["data"] for saved in self.workshop.cars.values()):
            return "fit"
        if not frame.get("connected") or not self.session.single or not self.page:
            return "idle"
        mine = self.car
        return "" if mine and mine["model"] == car and mine["folder"] in folders else "other_car"

    # --- Live ---
    def update(self, frame: dict[str, Any], now: float) -> bool:
        """Once per frame. Returns whether the phone should redraw."""
        if now >= self._next_look:
            self._next_look = now + LOOK_SEC
            self._look()
        if now >= self._next_log and (self.button or self._message.get("note")):
            self._next_log = now + QUICK_SEC
            self.session.look()
        live = is_eifel_free_roam(frame)
        car = frame.get("car") or {}
        if live and (car.get("x") or car.get("z")):
            self._spot = (float(car.get("x") or 0.0), float(car.get("z") or 0.0))
        self.problem = self._find_problem(frame)
        self._driving = live and int(frame.get("status_code") or 0) == 2 and bool(frame.get("physics_valid", True))
        still = self._driving and abs(float(car.get("speed_kmh") or 0.0)) < STILL_KMH
        self._follow_job()
        self.watch.keys = {n: key for n, (key, why) in self.keys.items() if not why} if not self.problem and ingame_nav.game_writes else {}
        if self.watch.keys:
            self.watch.start()

        job, shown = self._job(), bool(self.page and self.page["on"])
        self.button = ""
        if not self.problem:
            if self.load:
                if shown and not self.load["leaving"] and self._near(self.load["dropoff"]):
                    self.button = "unload"
            elif self._aboard(job) and str(job["id"]) != self.taken_out and self._near(job["pickup"]):
                self.button = "load"

        clock = time.monotonic()
        need, on = self.need(), False
        if self.load and self.load["at"] and not self.load["leaving"] and not self.problem and not self._pressing:
            known = self.car["at"] is not None
            on = not need and (known or self.car["lost"]) and (shown or clock - self._last_press >= SETTLE_SEC)
            if on and shown:
                self.load["loaded"] = True
        self._may_press = (
            bool(need) and still and not shown and not self.problem and self.cargo.career.config["cargo_key"] and not self._blocked
            and ingame_nav.game_writes and self._sent.get("on") is False and clock - self._sent_at >= READ_SEC
            and clock - self.page["since"] >= HIDDEN_SEC
        )
        self._frame_at = clock
        self._say(on, shown)

        saved = json.dumps([self.load, self.count])
        if saved != self._saved:
            self._saved = saved
            self.cargo.db.set_meta_json("cargo_show", self.load)
            self.cargo.db.set_meta_json("cargo_count", self.count)
        seen = (self.problem, self._key_trouble(self.cargo.car_id()), self.state(job)) if job else None
        changed, self._seen = seen != self._seen, seen
        return changed

    def _say(self, on: bool, shown: bool) -> None:
        """The message for the app in the game."""
        note = ""
        if self.load and not self.load["leaving"] and not self.problem and (not shown or not on):
            state = self.state(self._job())["state"]
            keys = " and ".join(f"{k['key']} {k['times']}x" for k in self._keys_text())
            note = "Your phone has a question." if state == "ask" else f"Press {keys}." if state == "press" and keys else "Loading..."
        self._message = {"car": self.page["car"] if self.page else "", "on": on, "button": self.button, "note": note}

    # --- Pressing the key ---
    def pick_due(self) -> bool:
        """True when `pick` should run now, on another thread."""
        if not self._may_press or self._pressing or not self._in_front():
            return False
        self._pressing = True
        return True

    def pick(self) -> None:
        """Presses until the right object is up, or until something is no longer as it should be."""
        try:
            for _ in range(MOST):
                car, need = self.car, self.need()
                if not need or not self._may_press or time.monotonic() - self._frame_at > FRESH_SEC or not self._in_front():
                    return
                searching = car["at"] is None
                for number in list(need) if searching else list(need)[:1]:
                    self._press(self.keys[number][0])
                    self._last_press = time.monotonic()
                    self._further(car, number)
                if searching:
                    car["walked"] = car.get("walked", 0) + 1
                    self._steps = 0
        except OSError as exc:
            self._blocked = True
            print(f"[Cargo] Windows refused the key press: {exc}", flush=True)
        finally:
            self._pressing = False

    # --- The file ---
    def send_due(self, now: float) -> bool:
        if self._sending or not self._installed or not ingame_nav.game_writes:
            return False
        same = self._message == {k: self._sent.get(k) for k in self._message}
        idle = not (self._message["on"] or self._message["button"] or self._message["note"])
        if same and (idle or now - self._sent["now"] < REPEAT_SEC):
            return False
        self._sending = True
        return True

    def send(self, now: float) -> bool:
        try:
            with self._lock:
                message = dict(self._message)
                ok = ingame_nav.write_for_game(self.app_dir / FILE_NAME, {"v": 1, "at": int(time.time() * 1000), **message}, FILE_SIZE)
                if ok:
                    if message["on"] != self._sent.get("on"):
                        self._sent_at = time.monotonic()
                    self._sent = {**message, "now": now}
                return ok
        finally:
            self._sending = False

    def close(self) -> None:
        """EifelRP closes: the cargo goes out with the weight, and comes back when EifelRP does."""
        self.watch.stop()
        self._may_press = False
        if self._sent.get("on") or self._sent.get("button") or self._sending:
            self._message = {**self._message, "on": False, "button": "", "note": ""}
            self.send(0.0)

    # --- The phone ---
    def _keys_text(self) -> list[dict[str, Any]]:
        return [{"number": n, "key": cargo_key.key_name(self.keys[n][0]), "times": times} for n, times in self.need().items() if n in self.keys]

    def state(self, job: dict[str, Any] | None) -> dict[str, Any]:
        """Where things stand with this job's object, for the phone."""
        if self.problem == "bind":
            return {"state": "bind", **self._key_trouble(self.cargo.car_id())}
        if self.problem:
            return {"state": self.problem}
        car, mine = self.car, bool(self.load and job and str(job["id"]) == self.load["job"])
        shown, by_hand = bool(self.page and self.page["on"]), not self.cargo.career.config["cargo_key"] or self._blocked
        if car["at"] is None:
            return {"state": "lost" if car["lost"] else "ask", "shown": mine and shown, "by_hand": by_hand}
        if not mine:
            return {"state": "before" if job and job.get("stage") == "to_pickup" else self.button or "without"}
        if shown and not self.need():
            return {"state": "shown"}
        if by_hand and self.need():
            return {"state": "press", "hide": shown, "keys": self._keys_text(), "blocked": self._blocked}
        return {"state": "busy"}

    def view(self, job: dict[str, Any], name: str) -> dict[str, Any] | None:
        return None if self.wanted(job) is None else {"name": name, "car": MENU_NAMES.get(self.cargo.car_id(), ""), **self.state(job)}

    def objects(self) -> list[dict[str, Any]]:
        """Everything that can be up in this car, for "What do you see?"."""
        names = {one.key: one.name for row in LOADS.values() for one in row if one}
        out = [{"at": list(at), "name": names[key], "places": [{"zone": z, "pieces": n} for z, n in places]}
               for at, (key, places) in layout(self.cargo.car_id()).items()]
        return sorted(out, key=lambda row: (row["name"], len(row["places"])))

    def tell(self, what: str, at: list[int] | None = None) -> None:
        """What the player says about the object: "fresh", "lost", "seen" (with its position) or "next"."""
        car = self.car
        if self.problem or not car:
            raise ValueError("Get in the car in single player free roam first.")
        if what == "fresh" and car["at"] is None:
            car.update(at=[0] * len(stops(car["model"])), lost=False)
        elif what == "lost":
            car.update(at=None, lost=True, walked=0)
            self._steps = 0
        elif what == "seen" and tuple(at or ()) in layout(car["model"]):
            car.update(at=list(at), lost=False)
            self._steps = 0
        elif what == "next" and car["at"] is None and car["lost"]:
            if not self.cargo.career.config["cargo_key"]:
                raise ValueError("Cargo Key is off in Settings.")
            self._steps = 1
        else:
            raise ValueError("That isn't possible right now.")
