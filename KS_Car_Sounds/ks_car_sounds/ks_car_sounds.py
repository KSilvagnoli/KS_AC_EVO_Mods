"""
KS Car Sounds: the click of the turn signal lever springing back, and the parking brake going on and
off, in Assetto Corsa EVO.

A mod inside the game cannot play its own sounds, so this runs beside it. It only reads the live
data the game publishes for dashboards (steering, turn signals, car name) and plays sound files.
The KS Parking Brake helper tells it when the lever moves; without that helper the parking brake
stays silent.

It is a mod of its own: `with_game.py` starts it together with the game and closes it afterwards. The volumes are in the game's side menu (KS Car Sounds); that page writes them to the
game's log, where this program picks them up and keeps them in settings.json.

For the turn signal your own recordings win: put a WAV in the folder my_sounds, named like the car ("Mazda MX-5 NA.wav"),
or "all.wav" for every car whose lever springs back.

  --parent PID     close when that program closes
  --test [CAR]     play a car's sounds, for example: --test "Mazda MX-5 NA"
  --check          look through sounds.zip, handbrakes.zip and my_sounds for missing or unsuitable
                   files, and put the clicks in there now into "Listen to the clicks.html"

settings.json (the side menu wins while its page is installed):
  on                    false mutes everything
  volume                turn signal, 0 to 1
  parking_brake_volume  parking brake, 0 to 1 (0 switches it off)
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
import shutil
import struct
import sys
import tempfile
import time
import unicodedata
import wave
import zipfile

HERE = Path(__file__).resolve().parent
MAP_NAME = "Local\\acevo_pmf_graphics"
MAP_SIZE = 3200
LIVE = 2  # status while driving
OFF_STATUS, OFF_STEER, OFF_LEFT, OFF_RIGHT, OFF_HAZARD, OFF_CAR = 4, 156, 1493, 1494, 1496, 3086

TURNED_AT_LEAST = 30  # degrees towards the signal before a lever can spring back ...
COMING_BACK = 15  # ... and degrees already turned back; a signal switched off by hand is not the cam
CHECK_EVERY = 0.008
LOGS = Path.home() / "Saved Games" / "ACE" / "Logs"
FROM_GAME = re.compile(rb"KSCARSOUNDS (\{.*?\})")
DEFAULT_SETTINGS = {"on": True, "volume": 0.6, "parking_brake_volume": 0.6, "parking_brake_take": "vary"}
BOARD_NAME, BOARD_SIZE = "Local\\KS_Parking_Brake_Board", 4  # written by KS Parking Brake
FADE_MS = 10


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

    def find_brake(self, name: str) -> str | None:
        """The car's parking brake sound. Race cars and cars that aren't in the list stay silent."""
        text = plain(name)
        for entry in self.silent:
            if entry["why"] == "race car" and any(f" {n} " in text for n in entry["names"]):
                return None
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

    def __init__(self) -> None:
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
            self.handle = self.k.OpenFileMappingW(4, False, MAP_NAME)
            self.view = self.k.MapViewOfFile(self.handle, 4, 0, 0, MAP_SIZE) if self.handle else None
            if not self.view:
                self.close()
                return None
            self.packet, self.moved = None, now
        raw = ctypes.string_at(self.view, MAP_SIZE)
        if raw[:4] != self.packet:
            self.packet, self.moved = raw[:4], now
        elif now - self.moved > 5:  # paused or closed: let go, so a restarted game is found again
            self.close()
            return None
        return raw


def louder(source: bytes, volume: float) -> bytes:
    try:
        with wave.open(io.BytesIO(source), "rb") as src:
            params, data = src.getparams(), src.readframes(src.getnframes())
    except (wave.Error, EOFError):
        return source
    if params.sampwidth != 2:
        return source  # a 24-bit or other file plays as it is
    samples = array.array("h", data)
    for i, value in enumerate(samples):
        samples[i] = int(value * volume)
    return wav_bytes(samples, params.nchannels, params.framerate)


def wav_bytes(samples: array.array, channels: int, rate: int) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as dst:
        dst.setnchannels(channels)
        dst.setsampwidth(2)
        dst.setframerate(rate)
        dst.writeframes(samples.tobytes())
    return out.getvalue()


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
                    "volume": min(1.0, max(0.0, float(said["signal"]) / 100)),
                    "parking_brake_volume": min(1.0, max(0.0, float(said["brake"]) / 100)),
                    "parking_brake_take": int(take) if take in ("1", "2", "3") else "vary",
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
        self.player, self.sound, self.made = player, None, None
        self.pairs: list[dict[bool, tuple[Path, array.array]]] = []
        self.take, self.last = None, None
        self.playing: tuple[array.array, float] | None = None
        self.cuts = 0

    def load(self, sound: str | None) -> None:
        """Have the car's six clips ready at the chosen volume."""
        self.player.load_settings()
        wanted = (sound, self.player.brake_volume)
        if wanted == self.made:
            return
        if sound != self.sound:
            self.sound, self.take, self.last = sound, None, None
        self.pairs = []
        try:
            if sound and self.player.brake_volume > 0:
                with zipfile.ZipFile(HERE / "handbrakes.zip") as pack:
                    entry = next((c for c in json.loads(pack.read("handbrakes.json"))["cars"] if c["sound"] == sound), None)
                    for pair in entry["takes"] if entry else []:
                        self.pairs.append({up: self.ready(pack, pair["pull" if up else "release"]) for up in (True, False)})
        except (OSError, KeyError, TypeError, ValueError, EOFError, wave.Error, zipfile.BadZipFile) as exc:
            self.pairs = []
            log(f"no parking brake sound: {exc}")
        self.made = wanted

    def ready(self, pack: zipfile.ZipFile, inside: str) -> tuple[Path, array.array]:
        data = louder(pack.read(inside), self.player.brake_volume)
        out = self.player.folder / f"{Path(inside).stem}_{round(self.player.brake_volume * 100)}.wav"
        if not out.exists():
            out.write_bytes(data)
        with wave.open(io.BytesIO(data), "rb") as src:
            return out, array.array("h", src.readframes(src.getnframes()))

    def choose(self) -> int:
        fixed = self.player.brake_take
        if fixed in (1, 2, 3) and fixed <= len(self.pairs):
            return fixed - 1
        others = [i for i in range(len(self.pairs)) if i != self.last]
        return random.choice(others or [0])

    def play(self, up: bool, now: float) -> str | None:
        if not self.pairs:
            return None
        if up or self.take is None:  # the release belongs to the pull before it
            self.take = self.last = self.choose()
        path, samples = self.pairs[self.take][up]
        if self.playing:
            old, started = self.playing
            at = int((now - started) * 48000)
            if at < len(old):
                path, samples = self.cut_over(old, at, samples)
        self.player.play(path)
        self.playing = (samples, now)
        return f"{'pull' if up else 'release'}, take {self.take + 1}"

    def cut_over(self, old: array.array, at: int, new: array.array) -> tuple[Path, array.array]:
        """The new sound with the last one fading out under its start, so cutting it off doesn't click."""
        mixed, length = array.array("h", new), min(48 * FADE_MS, len(old) - at, len(new))
        for i in range(length):
            mixed[i] = max(-32768, min(32767, mixed[i] + int(old[at + i] * (1 - i / length))))
        self.cuts = (self.cuts + 1) % 4
        out = self.player.folder / f"cut_{self.cuts}.wav"
        out.write_bytes(wav_bytes(mixed, 1, 48000))
        return out, mixed


class Player:
    def __init__(self) -> None:
        self.folder = Path(tempfile.gettempdir()) / "ks_car_sounds"
        shutil.rmtree(self.folder, ignore_errors=True)
        self.folder.mkdir(exist_ok=True)
        self.on = True
        self.volume, self.stamp = DEFAULT_SETTINGS["volume"], None
        self.brake_volume = DEFAULT_SETTINGS["parking_brake_volume"]
        self.brake_take = DEFAULT_SETTINGS["parking_brake_take"]
        self.takes: dict[str, list[str]] = {}
        self.pack_stamp, self.spare = None, "toyota_gr86"

    def load_settings(self) -> None:
        path = HERE / "settings.json"
        try:
            stamp = path.stat().st_mtime_ns
            if stamp != self.stamp:
                self.stamp = stamp
                now = {**DEFAULT_SETTINGS, **json.loads(path.read_text(encoding="utf-8"))}
                self.volume = min(1.0, max(0.0, float(now["volume"])))
                self.brake_volume = min(1.0, max(0.0, float(now["parking_brake_volume"])))
                self.brake_take = now["parking_brake_take"]
                self.on = bool(now["on"])
        except (OSError, ValueError, TypeError):
            pass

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

    def prepare(self, sound: str, car: str = "") -> list[Path]:
        """The car's sounds at the chosen volume, as ready files. Empty when there are none."""
        self.load_settings()
        own, ready = self.own(car), []
        try:
            files = [own] if own else self.pack().get(sound) or self.pack().get(self.spare) or []
            for number, file in enumerate(files, 1):
                stamp = own.stat().st_mtime_ns if own else self.pack_stamp
                name = own.stem if own else f"{sound}_{number}"
                out = self.folder / f"{name}_{stamp}_{round(self.volume * 100)}.wav"
                if not out.exists():
                    if own:
                        source = own.read_bytes()
                    else:
                        with zipfile.ZipFile(HERE / "sounds.zip") as pack:
                            source = pack.read(file)
                    out.write_bytes(louder(source, self.volume))
                ready.append(out)
        except (OSError, KeyError, zipfile.BadZipFile):
            pass  # being replaced right now, or damaged: the next check tries again
        return ready

    def play(self, path: Path, wait: bool = False) -> None:
        import winsound

        flags = winsound.SND_FILENAME | winsound.SND_NODEFAULT | (0 if wait else winsound.SND_ASYNC)
        winsound.PlaySound(str(path), flags)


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


def follow(game, player: Player, cars: Cars, board, menu, still_wanted) -> None:
    lever, car, sound, ready, next_check, turn = Lever(), None, None, [], 0.0, 0
    brake, brake_sound = BrakeSounds(player), None
    while True:
        now = time.monotonic()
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
            if sound:
                ready = player.prepare(sound, car)
            brake.load(brake_sound)
            if said and said["tried"] == "signal" and ready:
                player.play(ready[0])
            elif said and said["tried"] == "brake":
                brake.play(True, now)
        moved = board.news()
        raw = game.read()
        if raw is None:
            time.sleep(0.5)
            continue
        live, left, right, hazard, steer, name = decode(raw)
        if name and name != car:
            car = name
            sound, why = cars.find(name)
            ready = player.prepare(sound, car) if sound else []
            brake_sound = cars.find_brake(name)
            brake.load(brake_sound)
            log(f"{name}: {sound or 'no sound'} ({why}), parking brake: {brake_sound or 'no sound'}")
        if moved is not None and live and player.on:
            played = brake.play(moved, now)
            if played:
                log(f"parking brake {played}, {car}")
        if lever.step(live, left, right, hazard, steer) and ready and player.on:
            player.play(ready[turn % len(ready)])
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
            problems.append(f"{name}: {p.sampwidth * 8}-bit, so it ignores the volume setting (16-bit works best)")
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
    for path in sorted((HERE / "my_sounds").glob("*.wav")):
        look(f"my_sounds/{path.name}", path.read_bytes())
    covered = sum(entry["sound"] in pack for entry in cars.cars)
    print(f"{covered} of {len(cars.cars)} cars have a sound, {sum(map(len, pack.values()))} files in sounds.zip")
    print(f"{len(brakes)} cars have a parking brake, {sum(2 * len(c['takes']) for c in brakes.values())} files in handbrakes.zip")
    print("\n".join(problems) if problems else "No problems found.")
    return 1 if problems else 0


def refresh_page(cars: Cars, player: Player) -> None:
    page = HERE / "Listen to the clicks.html"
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
    """The name is the one this mod had first, so an old copy started by EifelRP steps aside too."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW(None, False, "KS_Signal_Sounds")
    return ctypes.get_last_error() != 183


def main() -> int:
    args = argparse.ArgumentParser()
    args.add_argument("--parent", type=int)
    args.add_argument("--test", nargs="?", const="Mazda MX-5 NA")
    args.add_argument("--check", action="store_true")
    opts = args.parse_args()
    cars, player = Cars(), Player()
    player.spare = cars.other
    if opts.check:
        result = check(cars, player)
        refresh_page(cars, player)
        return result
    if opts.test:
        sound, why = cars.find(opts.test)
        print(f"{opts.test}: {sound or 'no sound'} ({why})")
        if sound:
            for path in player.prepare(sound, opts.test):
                player.play(path, wait=True)
                time.sleep(0.5)
        brake = BrakeSounds(player)
        brake.load(cars.find_brake(opts.test))
        print(f"Parking brake: {brake.sound or 'no sound'}")
        for pair in brake.pairs:
            for up in (True, False):
                player.play(pair[up][0], wait=True)
                time.sleep(0.5)
        return 0
    if not only_one():
        print("KS Car Sounds is already running.")
        return 0
    log("on")
    try:
        follow(GameData(), player, cars, BrakeBoard(), SideMenu(), parent_check(opts.parent))
    except KeyboardInterrupt:
        pass
    log("off")
    return 0


if __name__ == "__main__":
    sys.exit(main())
