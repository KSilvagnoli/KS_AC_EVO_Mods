"""
KS Car Sounds: sounds Assetto Corsa EVO leaves out. The click of the turn signal lever springing back,
the parking brake going on and off, a hot engine ticking after you switch it off, the motors of
pop-up headlights, the gear lever or shift paddles, things you carry, switches, pedals, warning tones,
the fuel pump, the radiator fan, rattles, brake squeal, reverse gear and passengers.

A mod inside the game cannot play its own sounds, so this runs beside it. It only reads the live
data the game publishes for dashboards (steering, lights, revs, car name) and plays sound files.
The KS Parking Brake helper tells it when the lever moves; without that helper the parking brake
stays silent. Another program, such as EifelRP, can say what's on board and how worn the car is
(see board_note.py); nothing here needs it.

It is a mod of its own: `with_game.py` starts it together with the game and closes it afterwards. The
volumes are in the game's side menu (KS Car Sounds); that page writes them to the game's log, where
this program picks them up and keeps them in settings.json. `mixer.py` does the playing, with as many
sounds at once as needed.

For the turn signal your own recordings win: put a WAV in the folder my_sounds, named like the car
("Mazda MX-5 NA.wav"), or "all.wav" for every car whose lever springs back.

Each of the other sounds has its own file; those in FOLLOWERS share what is in sound.py.

  --parent PID     close when that program closes
  --test [CAR]     play a car's sounds, for example: --test "Mazda MX-5 NA"
  --check          look through sounds.zip, handbrakes.zip, sets and my_sounds for missing or unsuitable
                   files, and put the clicks in there now into "Listen to the clicks.html"

settings.json (the side menu wins while its page is installed):
  on                    false mutes everything
  volume                turn signal, 0 to 1
  parking_brake_volume  parking brake, 0 to 1 (0 switches it off)
  engine_volume         engine ticking, 0 to 1 (0 switches it off)
  popup_volume          pop-up headlights, 0 to 1 (0 switches them off)
  shifter_volume        gear lever and paddles, 0 to 1 (0 switches them off)
  cargo_volume          things you carry, 0 to 1 (0 switches them off)
  ..._volume            the same for every other sound, see VOLUMES
  speed_chime_in_others true rings the 65 mph chime in six more Japanese cars, not only in the AE86
  cargo                 the kinds of cargo you carry, like ["tools", "tires"]; see cargo.py
  cargo_place           "seat" or "trunk", where you put them
  parking_brake_take    "vary", or 1, 2 or 3 for the same performance every time
"""
from __future__ import annotations

import argparse
import array
import base64
import ctypes
import io
import json
import mmap
from pathlib import Path
import random
import re
import struct
import sys
import time
import unicodedata
import wave
import zipfile

import board_note
import brake_squeal
import cargo
import chimes
import engine_ticking
import fuel_pump
import live as live_data
from mixer import Clip, Mixer
import passengers
import pedals
import popup_headlights
import radiator_fan
import rattles
import reverse
import shifter
import soundset
import speed_chime
import switches

VERSION = "1.8.2"
HERE = Path(__file__).resolve().parent
MAP_NAME = "Local\\acevo_pmf_graphics"
MAP_SIZE = 3200
LIVE = 2  # status while driving
OFF_STATUS, OFF_STEER, OFF_LEFT, OFF_RIGHT, OFF_HAZARD, OFF_CAR = 4, 156, 1493, 1494, 1496, 3086

TURNED_AT_LEAST = 30  # degrees towards the signal before a lever can spring back ...
COMING_BACK = 15  # ... and degrees already turned back; a signal switched off by hand is not the cam
CHECK_EVERY = 0.008
ENGINE_EVERY = 0.05
LOGS = Path.home() / "Saved Games" / "ACE" / "Logs"
FROM_GAME = re.compile(rb"KSCARSOUNDS (\{.*?\})")
VOLUMES = {  # name in the side menu's report: name in settings.json, and what it starts with
    "signal": ("volume", 0.6),
    "brake": ("parking_brake_volume", 0.6),
    "engine": ("engine_volume", 0.85),
    "popups": ("popup_volume", 0.6),
    "shifter": ("shifter_volume", 0.6),
    "cargo": ("cargo_volume", 0.6),
    "switches": ("switches_volume", 0.6),
    "pedals": ("pedals_volume", 0.6),
    "chimes": ("chimes_volume", 0.6),
    "kinkon": ("speed_chime_volume", 0.6),
    "pump": ("fuel_pump_volume", 0.6),
    "fan": ("radiator_fan_volume", 0.6),
    "rattles": ("rattles_volume", 0.6),
    "squeal": ("brake_squeal_volume", 0.6),
    "reverse": ("reverse_volume", 0.6),
    "riders": ("passengers_volume", 0.6),
}
FOLLOWERS = {  # the same names, for the sounds that share `Sound`
    "switches": switches.Switches, "pedals": pedals.Pedals, "chimes": chimes.Chimes, "kinkon": speed_chime.SpeedChime,
    "pump": fuel_pump.FuelPump, "fan": radiator_fan.RadiatorFan, "rattles": rattles.Rattles,
    "squeal": brake_squeal.BrakeSqueal, "reverse": reverse.Reverse, "riders": passengers.Passengers,
}
SETTLED, PAUSED = 1.0, 0.5  # seconds in a car, or after a pause, before a change counts; seconds that make a pause
DEFAULT_SETTINGS = {
    "on": True,
    **dict(VOLUMES.values()),
    "parking_brake_take": "vary",
    "cargo": [],
    "cargo_place": "seat",
    "speed_chime_in_others": False,
}
BOARD_NAME, BOARD_SIZE = "Local\\KS_Parking_Brake_Board", 4  # written by KS Parking Brake
CUT_FADE = 0.01  # seconds; a lever that turns around cuts its own sound off without a click


def part(value: float) -> float:
    """Between 0 and 1."""
    return min(1.0, max(0.0, value))


def plain(name: str) -> str:
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return " " + re.sub(r"[^a-z0-9]+", " ", text).strip() + " "


class Cars:
    def __init__(self) -> None:
        data = json.loads((HERE / "cars.json").read_text(encoding="utf-8"))
        self.silent, self.cars, self.other = data["silent"], data["cars"], data["other"]

    def find(self, name: str) -> tuple[str | None, str]:
        """The car's sound (None: it has no lever that springs back) and why."""
        text = plain(name)
        for entry in self.silent:
            if any(f" {n} " in text for n in entry["names"]):
                return None, entry["why"]
        for entry in self.cars:
            if any(f" {n} " in text for n in entry["names"]):
                return entry["sound"], entry["type"]
        return self.other, "not in the list"

    def find_own(self, name: str) -> str | None:
        """The car's key in the sound sets. None for race cars and cars that aren't in the list."""
        text = plain(name)
        for entry in self.silent:
            if entry["why"] == "race car" and any(f" {n} " in text for n in entry["names"]):
                return None
        return next((e["sound"] for e in self.cars if any(f" {n} " in text for n in e["names"])), None)

    def find_engine(self, name: str) -> str | None:
        """Whose ticking the car uses. Race cars and others without their own borrow a related one; a
        car that isn't in the list stays silent, because it could be electric."""
        text = plain(name)
        for entry in self.silent:
            if any(f" {n} " in text for n in entry["names"]):
                return entry.get("engine")
        return next((e["sound"] for e in self.cars if any(f" {n} " in text for n in e["names"])), None)


class Lever:
    """Follows the signal and the wheel; `step` is True at the moment the lever springs back."""

    def __init__(self) -> None:
        self.side, self.peak = 0, 0
        self.by_hand = False  # the last step saw the signal go off without the lever springing back

    def step(self, live: bool, left: bool, right: bool, hazard: bool, steer: int) -> bool:
        side = 0 if not live or hazard or left == right else (1 if right else -1)
        before, peak = self.side, self.peak
        if side != before:
            self.side, self.peak = side, 0
        if side:
            self.peak = max(self.peak, steer * side)
        went_off = before != 0 and live and not (left or right or hazard)
        sprang_back = went_off and peak >= TURNED_AT_LEAST and steer * before <= peak - COMING_BACK
        self.by_hand = went_off and not sprang_back
        return sprang_back


class GameData:
    """Read-only view of the game's shared memory."""

    def __init__(self, name: str, size: int) -> None:
        self.name, self.size = name, size
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenFileMappingW.restype = ctypes.c_void_p
        k.OpenFileMappingW.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p]
        k.MapViewOfFile.restype = ctypes.c_void_p
        k.MapViewOfFile.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_size_t]
        k.UnmapViewOfFile.argtypes = [ctypes.c_void_p]
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        self.k, self.handle, self.view = k, None, None
        self.packet, self.moved = None, 0.0

    def close(self) -> None:
        if self.view:
            self.k.UnmapViewOfFile(self.view)
        if self.handle:
            self.k.CloseHandle(self.handle)
        self.view = self.handle = None

    def read(self) -> bytes | None:
        now = time.monotonic()
        if not self.view:
            self.handle = self.k.OpenFileMappingW(4, False, self.name)
            self.view = self.k.MapViewOfFile(self.handle, 4, 0, 0, self.size) if self.handle else None
            if not self.view:
                self.close()
                return None
            self.packet, self.moved = None, now
        raw = ctypes.string_at(self.view, self.size)
        if raw[:4] != self.packet:
            self.packet, self.moved = raw[:4], now
        elif now - self.moved > 5:  # paused or closed: let go, so a restarted game is found again
            self.close()
            return None
        return raw


class BrakeBoard:
    """Reads what KS Parking Brake shows (see `Board` there). `news` is True or False when the lever
    was heard going up or down, None when nothing happened."""

    def __init__(self) -> None:
        try:
            self.memory = mmap.mmap(-1, BOARD_SIZE, tagname=BOARD_NAME)
        except (OSError, TypeError, ValueError) as exc:
            self.memory = None
            log(f"no link to KS Parking Brake: {exc}")
        self.times = self.value() // 2

    def value(self) -> int:
        return struct.unpack("<I", self.memory[:4])[0] if self.memory else 0

    def news(self) -> bool | None:
        value = self.value()
        if value // 2 == self.times:
            return None
        self.times = value // 2
        return bool(value & 1)


class SideMenu:
    """Picks up what the mod's page in the game writes to the game's log."""

    def __init__(self, folder: Path = LOGS) -> None:
        self.folder, self.path, self.at = folder, None, 0

    def news(self) -> dict | None:
        """The newest settings since the last call. `tried` is the volume the player just moved."""
        try:
            path = max(self.folder.glob("log-*.txt"), key=lambda p: p.name, default=None)
            if path is None:
                return None
            fresh = path != self.path
            if fresh:
                self.path, self.at = path, 0
            size = path.stat().st_size
            if size <= self.at:
                return None
            with open(path, "rb") as log_file:
                log_file.seek(self.at)
                data = log_file.read()
        except OSError:
            return None
        end = data.rfind(b"\n") + 1  # a half-written line waits for the next time
        self.at += end
        found = FROM_GAME.findall(data[:end])
        if not found:
            return None
        try:
            said = json.loads(found[-1])
            take = str(said["take"])
            return {
                "settings": {
                    "on": bool(said["on"]),
                    "parking_brake_take": int(take) if take in ("1", "2", "3") else "vary",
                    **{name: part(float(said[key]) / 100) for key, (name, _) in VOLUMES.items() if key in said},
                    **({"cargo": [str(name) for name in said["load"]]} if "load" in said else {}),
                    **({"cargo_place": str(said["where"])} if "where" in said else {}),
                    **({"speed_chime_in_others": bool(said["others"])} if "others" in said else {}),
                },
                "tried": "" if fresh else str(said.get("tried") or ""),
            }
        except (KeyError, TypeError, ValueError):
            return None


def keep_settings(new: dict) -> None:
    path = HERE / "settings.json"
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    if not isinstance(old, dict) or {**old, **new} != old:
        path.write_text(json.dumps({**(old if isinstance(old, dict) else {}), **new}, indent=2) + "\n", encoding="utf-8")


class BrakeSounds:
    """The parking brake of the car being driven: three matched pairs of pull and release."""

    def __init__(self, player: Player) -> None:
        self.player, self.sound = player, None
        self.pairs: list[dict[bool, Clip]] = []
        self.take, self.last, self.voice = None, None, None

    def load(self, sound: str | None) -> None:
        """Have the car's six clips ready."""
        if sound == self.sound:
            return
        self.sound, self.take, self.last, self.pairs = sound, None, None, []
        if not sound:
            return
        try:
            with zipfile.ZipFile(HERE / "handbrakes.zip") as pack:
                entry = next((c for c in json.loads(pack.read("handbrakes.json"))["cars"] if c["sound"] == sound), None)
                self.pairs = [
                    {True: Clip(pack.read(pair["pull"])), False: Clip(pack.read(pair["release"]))}
                    for pair in (entry["takes"] if entry else [])
                ]
        except (OSError, KeyError, TypeError, ValueError, zipfile.BadZipFile) as exc:
            log(f"no parking brake sound: {exc}")

    def choose(self) -> int:
        fixed = self.player.settings["parking_brake_take"]
        if fixed in (1, 2, 3) and fixed <= len(self.pairs):
            return fixed - 1
        others = [i for i in range(len(self.pairs)) if i != self.last]
        return random.choice(others or [0])

    def play(self, up: bool) -> str | None:
        if not self.pairs or self.player.settings["parking_brake_volume"] <= 0:
            return None
        if up or self.take is None:  # the release belongs to the pull before it
            self.take = self.last = self.choose()
        if self.voice:
            self.voice.stop(CUT_FADE)  # one lever: turning it around ends the sound it was making
        self.voice = self.player.mixer.play(self.pairs[self.take][up], self.player.settings["parking_brake_volume"])
        return f"{'pull' if up else 'release'}, take {self.take + 1}"


class Player:
    """The settings, and the turn signal clips of the car being driven."""

    def __init__(self, mixer: Mixer | None) -> None:
        self.mixer = mixer
        self.settings, self.stamp = dict(DEFAULT_SETTINGS), None
        self.takes: dict[str, list[str]] = {}
        self.pack_stamp, self.spare = None, "toyota_gr86"
        self.made, self.clips = None, []

    def load_settings(self) -> None:
        path = HERE / "settings.json"
        try:
            stamp = path.stat().st_mtime_ns
            if stamp != self.stamp:
                self.stamp = stamp
                now = {**DEFAULT_SETTINGS, **json.loads(path.read_text(encoding="utf-8"))}
                for name, _ in VOLUMES.values():
                    now[name] = part(float(now[name]))
                if not isinstance(now["cargo"], list):
                    now["cargo"] = []
                self.settings = now
        except (OSError, ValueError, TypeError):
            pass

    @property
    def on(self) -> bool:
        return bool(self.settings["on"])

    def own(self, car: str) -> Path | None:
        """The user's own recording for this car, if there is one."""
        files = sorted((HERE / "my_sounds").glob("*.wav"), key=lambda f: -len(f.stem))
        named = [f for f in files if plain(f.stem) in plain(car)]
        return (named or [f for f in files if f.stem.lower() == "all"] or [None])[0]

    def pack(self) -> dict[str, list[str]]:
        """What sounds.zip holds: the takes of each car ("name_1.wav", "name_2.wav", or just "name.wav")."""
        stamp = (HERE / "sounds.zip").stat().st_mtime_ns
        if stamp != self.pack_stamp:
            takes: dict[str, list[str]] = {}
            with zipfile.ZipFile(HERE / "sounds.zip") as pack:
                for inside in sorted(pack.namelist()):
                    if inside.lower().endswith(".wav"):
                        takes.setdefault(re.sub(r"_\d+$", "", inside.rsplit("/", 1)[-1][:-4].lower()), []).append(inside)
            self.takes, self.pack_stamp = takes, stamp
        return self.takes

    def prepare(self, sound: str | None, car: str = "") -> list[Clip]:
        """The car's clicks, read again only when the car or a file changed. Empty when there are none."""
        if not sound:
            return []
        own = None
        try:
            own = self.own(car)
            wanted = (sound, own, own.stat().st_mtime_ns if own else (HERE / "sounds.zip").stat().st_mtime_ns)
            if wanted == self.made:
                return self.clips
            if own:
                clips = [Clip(own.read_bytes())]
            else:
                files = self.pack().get(sound) or self.pack().get(self.spare) or []
                with zipfile.ZipFile(HERE / "sounds.zip") as pack:
                    clips = [Clip(pack.read(file)) for file in files]
            self.made, self.clips = wanted, clips
        except ValueError as exc:  # not a WAV this can play; say so once
            log(f"{own.name if own else 'sounds.zip'}: {exc}")
            self.made, self.clips = wanted, []
        except (OSError, KeyError, zipfile.BadZipFile):
            return []  # being replaced right now, or damaged: the next check tries again
        return self.clips


def decode(raw: bytes) -> tuple[bool, bool, bool, bool, int, str]:
    status, steer = struct.unpack_from("<i", raw, OFF_STATUS)[0], struct.unpack_from("<i", raw, OFF_STEER)[0]
    name = raw[OFF_CAR:OFF_CAR + 33].split(b"\0")[0].decode("utf-8", "replace").strip()
    return status == LIVE, raw[OFF_LEFT] == 1, raw[OFF_RIGHT] == 1, raw[OFF_HAZARD] == 1, steer, name


def log(text: str) -> None:
    line = time.strftime("%H:%M:%S ") + text
    print(line, flush=True)
    try:
        path = HERE / "log.txt"
        fresh = not path.exists() or path.stat().st_size > 200_000
        with open(path, "w" if fresh else "a", encoding="utf-8") as out:
            out.write(line + "\n")
    except OSError:
        pass


def follow(game, player: Player, cars: Cars, board, menu, still_wanted, physics=None) -> None:
    lever, car, sound, ready, next_check, turn = Lever(), None, None, [], 0.0, 0
    brake, mixer = BrakeSounds(player), player.mixer
    engine, next_engine = engine_ticking.EngineTicking(mixer, log), 0.0
    popups = popup_headlights.PopupHeadlights(mixer, log)
    lever_sounds = shifter.Shifter(mixer, log)
    things, next_look = cargo.Cargo(mixer, log), 0.0
    note = board_note.BoardNote(log)
    more = {key: kind(mixer, note, log) for key, kind in FOLLOWERS.items()}
    seated, seen = 0.0, float("-inf")  # since when in this car without a pause; the last reading
    while True:
        now = time.monotonic()
        mixer.tick()
        if now >= next_check:
            next_check = now + 1
            if not still_wanted():
                return
            said = menu.news()
            if said:
                try:
                    keep_settings(said["settings"])
                except OSError as exc:
                    log(f"settings not saved: {exc}")
            player.load_settings()
            engine.volume, popups.volume = player.settings["engine_volume"], player.settings["popup_volume"]
            lever_sounds.volume = player.settings["shifter_volume"] if player.on else 0.0
            things.volume = player.settings["cargo_volume"] if player.on else 0.0
            things.picked, things.place = list(player.settings["cargo"]), str(player.settings["cargo_place"])
            for key, one in more.items():
                one.volume = player.settings[VOLUMES[key][0]] if player.on else 0.0
            more["kinkon"].others = bool(player.settings["speed_chime_in_others"])
            ready = player.prepare(sound, car)
            if said and said["tried"] in more:
                more[said["tried"]].sample()
            elif said and said["tried"] == "signal" and ready:
                mixer.play(ready[0], player.settings["volume"])
            elif said and said["tried"] == "brake":
                brake.play(True)
            elif said and said["tried"] == "engine":
                engine.sample()
            elif said and said["tried"] == "popups":
                popups.sample()
            elif said and said["tried"] == "shifter":
                lever_sounds.sample()
            elif said and said["tried"] == "cargo":
                things.sample(now)
        moved = board.news()
        raw = game.read()
        if raw is None:
            for one in more.values():
                one.quiet()
            time.sleep(0.02 if mixer.voices else 0.5)
            continue
        live, left, right, hazard, steer, name = decode(raw)
        if name and name != car:
            car = name
            sound, why = cars.find(name)
            ready = player.prepare(sound, car)
            brake.load(cars.find_own(name))
            engine.load(cars.find_engine(name))
            popups.load(cars.find_own(name))
            lever_sounds.load(cars.find_own(name), plain(name))
            for one in more.values():
                one.load(cars.find_own(name))
            seated = now
            log(f"{name}: {sound or 'no sound'} ({why}), parking brake: {brake.sound or 'no sound'}, "
                f"engine: {engine.sounds.car if engine.sounds.clips else 'no sound'}"
                + (", pop-up headlights" if popups.sounds.clips else "")
                + (", " + ("paddles" if lever_sounds.paddles else "gear lever") if lever_sounds.sounds.clips else "")
                + f", {sum(bool(one.sounds.clips) for one in more.values())} of {len(more)} other sounds")
        popups.step(now, live and player.on, raw[popup_headlights.OFF_RAISED] == 1)
        if live and now >= next_look:
            next_look = now + 1
            note.look(car)
            things.look(now, note.items)
            engine.trouble, lever_sounds.worn = note.sounds["engine"], note.sounds["gearbox"]
        data = physics.read() if physics and live else None
        state = live_data.decode(raw, data) if data else None
        if state is None:  # paused, or in a menu
            data = None
            for one in more.values():
                one.quiet()
        else:
            if now - seen > PAUSED:
                seated = now
            seen = now
            state.settled = now - seated > SETTLED
            state.heat, state.combustion, state.paddles = engine.heat.value, bool(engine.sounds.clips), lever_sounds.paddles
            for one in more.values():
                one.step(now, state)
        if data and now >= next_engine:
            next_engine = now + ENGINE_EVERY
            gas = struct.unpack_from("<f", data, engine_ticking.OFF_GAS)[0]
            revs = struct.unpack_from("<i", data, engine_ticking.OFF_REVS)[0]
            engine.step(now, gas, revs, struct.unpack_from("<i", data, engine_ticking.OFF_MAX_REVS)[0])
        if data:
            lever_sounds.step(now, struct.unpack_from("<i", data, shifter.OFF_GEAR)[0])
            things.step(now, struct.unpack_from("<3f", data, cargo.OFF_G), struct.unpack_from("<f", data, cargo.OFF_SPEED)[0])
        if moved is not None and live and player.on:
            played = brake.play(moved)
            if played:
                log(f"parking brake {played}, {car}")
        if lever.step(live, left, right, hazard, steer) and ready and player.on:
            mixer.play(ready[turn % len(ready)], player.settings["volume"])
            turn += 1
            log(f"click, {car}")
        elif lever.by_hand:
            log("signal off by hand, no click")
        time.sleep(CHECK_EVERY)


def check(cars: Cars, player: Player) -> int:
    """Is every car covered, and is each file short, prompt and loud enough? Prints what is not."""
    problems = []

    def look(name: str, data: bytes, longest: int = 600, latest: int = 30) -> None:
        try:
            with wave.open(io.BytesIO(data), "rb") as src:
                p, raw = src.getparams(), src.readframes(src.getnframes())
        except (wave.Error, EOFError) as exc:
            problems.append(f"{name}: not a plain WAV ({exc})")
            return
        if p.sampwidth != 2:
            problems.append(f"{name}: {p.sampwidth * 8}-bit, which plays fine but can't be checked here")
            return
        samples = array.array("h", raw)
        peak = max((abs(v) for v in samples), default=0)
        if peak < 800:
            problems.append(f"{name}: silent or almost silent")
            return
        start = next(i for i, v in enumerate(samples) if abs(v) > peak * 0.1) / p.nchannels / p.framerate * 1000
        length = p.nframes / p.framerate * 1000
        if start > latest:
            problems.append(f"{name}: starts {start:.0f} ms late")
        if length > longest:
            problems.append(f"{name}: {length:.0f} ms long")
        if sum(abs(v) >= 32767 for v in samples) > 8:
            problems.append(f"{name}: clipped")

    pack = player.pack()
    with zipfile.ZipFile(HERE / "sounds.zip") as files:
        for entry in cars.cars:
            if entry["sound"] not in pack:
                problems.append(f"{entry['name']}: no sound ({entry['sound']}_1.wav is missing)")
            for inside in pack.get(entry["sound"], []):
                look(inside, files.read(inside))
    brakes = {}
    try:
        with zipfile.ZipFile(HERE / "handbrakes.zip") as files:
            brakes = {c["sound"]: c for c in json.loads(files.read("handbrakes.json"))["cars"]}
            for entry in cars.cars:
                if entry["sound"] not in brakes:
                    problems.append(f"{entry['name']}: no parking brake sound")
            for entry in brakes.values():
                for pair in entry["takes"]:
                    for inside in (pair["pull"], pair["release"]):
                        look(inside, files.read(inside), longest=1500, latest=100)
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as exc:
        problems.append(f"handbrakes.zip: {exc}")
    for path in sorted(soundset.SETS.glob("*.zip")):
        # Long ones and late starts are fine here: creaks and doors begin softly.
        count, files, wrong = soundset.problems(path, {e["sound"] for e in cars.cars}, lambda n, d: look(n, d, 15000, 600))
        problems += wrong
        print(f"{count} {'kinds' if path.stem == 'cargo' else 'cars'}, {files} files in {path.name}")
    for path in sorted((HERE / "my_sounds").glob("*.wav")):
        look(f"my_sounds/{path.name}", path.read_bytes())
    covered = sum(entry["sound"] in pack for entry in cars.cars)
    print(f"{covered} of {len(cars.cars)} cars have a sound, {sum(map(len, pack.values()))} files in sounds.zip")
    print(f"{len(brakes)} cars have a parking brake, {sum(2 * len(c['takes']) for c in brakes.values())} files in handbrakes.zip")
    print("\n".join(problems) if problems else "No problems found.")
    return 1 if problems else 0


def refresh_page(cars: Cars, player: Player) -> None:
    page = HERE / "Listen to the clicks.html"
    if not page.is_file():
        return  # not part of the download
    pack, sounds = player.pack(), {}
    with zipfile.ZipFile(HERE / "sounds.zip") as files:
        for entry in cars.cars:
            own = player.own(entry["name"])
            takes = [own.read_bytes()] if own else [files.read(inside) for inside in pack.get(entry["sound"], [])]
            sounds[entry["sound"]] = [base64.b64encode(data).decode() for data in takes]
    text = page.read_text(encoding="utf-8")
    start, end = text.index("const S=") + len("const S="), text.index(",N={}")
    script = text[end:].replace("+1)%3", "+1)%S[k].length")
    page.write_text(text[:start] + json.dumps(sounds) + script, encoding="utf-8")
    print(f"Updated {page.name}. Open it to hear them.")


def parent_check(pid: int | None):
    if not pid:
        return lambda: True
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = ctypes.c_void_p
    k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    handle = k.OpenProcess(0x00100000, False, pid)  # only to notice that it closed
    return lambda: bool(handle) and k.WaitForSingleObject(handle, 0) == 258


def only_one() -> bool:
    """Says in the log why it stops, or that the first version of this mod runs as well."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)

    def taken(name: str) -> bool:
        k.CreateMutexW(None, False, name)
        return ctypes.get_last_error() == 183

    if taken("KS_Car_Sounds"):
        log("another copy of KS Car Sounds is already running, so this one stops")
        return False
    if taken("KS_Signal_Sounds"):  # what the first version called itself; one that starts later steps aside
        log("the old ks_signal_sounds is running too: turn signal and parking brake play twice until it's closed")
    return True


def test(cars: Cars, player: Player, name: str) -> int:
    """Every sound of a car one after the other, then both kinds at once."""
    player.spare = cars.other
    player.load_settings()
    sound, why = cars.find(name)
    clicks, brake = player.prepare(sound, name), BrakeSounds(player)
    brake.load(cars.find_own(name))
    print(f"{name}: {sound or 'no sound'} ({why}), parking brake: {brake.sound or 'no sound'}")

    def one(clip: Clip, volume: float) -> None:
        player.mixer.play(clip, volume)
        time.sleep(clip.seconds if player.mixer.simple else 0)
        player.mixer.wait()
        time.sleep(0.4)

    ticking = engine_ticking.EngineTicking(player.mixer)
    if ticking.sounds.load(cars.find_engine(name)):
        print("Engine ticking")
        for kind in ("tick", "tick", "tick", "ping", "clunk"):
            one(ticking.sounds.pick(kind), player.settings["engine_volume"] * engine_ticking.LOUDEST * engine_ticking.GAIN[kind])
    popups = popup_headlights.PopupHeadlights(player.mixer)
    if popups.sounds.load(cars.find_own(name)):
        print("Pop-up headlights")
        for event in ("up", "down", "up", "down"):
            one(popups.sounds.pick(event), player.settings["popup_volume"] * popup_headlights.LOUDEST)
    lever = shifter.Shifter(player.mixer)
    lever.load(cars.find_own(name), plain(name))
    if lever.sounds.clips:
        print("Paddles" if lever.paddles else "Gear lever")
        for event in ("paddle_up", "paddle_down") if lever.paddles else ("in", "out", "in", "out", "in_hard", "out", "reverse"):
            one(lever.sounds.pick(event), player.settings["shifter_volume"] * shifter.LOUDEST * (shifter.PADDLES if lever.paddles else 1.0))
    for key, kind in FOLLOWERS.items():
        one = kind(player.mixer, board_note.BoardNote())
        one.volume = player.settings[VOLUMES[key][0]]
        if one.sounds.load(cars.find_own(name)):
            print(one.SET.replace("_", " ").capitalize())
            one.try_out()
            player.mixer.wait()
            time.sleep(0.4)
    things = cargo.Cargo(player.mixer)
    things.volume, things.picked = player.settings["cargo_volume"], list(player.settings["cargo"])
    if things.picked:
        print("Cargo: " + ", ".join(things.picked))
        for event in ("load", "slide_hard", "hit_hard", "rattle", "unload"):
            things.look(time.monotonic())
            for load in things.loads.values():
                player.mixer.wait()
                time.sleep(0.3)
                things.play(load, event, time.monotonic())
        player.mixer.wait()
    for clip in clicks:
        one(clip, player.settings["volume"])
    for pair in brake.pairs:
        one(pair[True], player.settings["parking_brake_volume"])
        one(pair[False], player.settings["parking_brake_volume"])
    if clicks and brake.pairs and not player.mixer.simple:
        print("Both at once")
        player.mixer.play(brake.pairs[0][True], player.settings["parking_brake_volume"])
        time.sleep(0.15)
        one(clicks[0], player.settings["volume"])
    player.mixer.close()
    return 0


def main() -> int:
    args = argparse.ArgumentParser()
    args.add_argument("--parent", type=int)
    args.add_argument("--test", nargs="?", const="Mazda MX-5 NA")
    args.add_argument("--check", action="store_true")
    opts = args.parse_args()
    cars = Cars()
    if opts.check:
        player = Player(None)
        result = check(cars, player)
        refresh_page(cars, player)
        return result
    if opts.test:
        return test(cars, Player(Mixer()), opts.test)
    if not only_one():
        return 0
    log(f"on, version {VERSION}")
    player = Player(Mixer(log))
    player.spare = cars.other
    try:
        follow(GameData(MAP_NAME, MAP_SIZE), player, cars, BrakeBoard(), SideMenu(), parent_check(opts.parent),
               GameData(*engine_ticking.PHYSICS))
    except KeyboardInterrupt:
        pass
    player.mixer.close()
    log("off")
    return 0


if __name__ == "__main__":
    sys.exit(main())
