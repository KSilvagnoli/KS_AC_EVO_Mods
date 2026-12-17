"""
KS Signal Sounds: plays the click of the turn signal lever springing back in Assetto Corsa EVO.

A mod inside the game cannot play its own sounds, so this runs beside it. It only reads the live
data the game publishes for dashboards (steering, turn signals, car name) and plays a sound file.

Your own recordings win: put a WAV in the folder my_sounds, named like the car ("Mazda MX-5 NA.wav"),
or "all.wav" for every car whose lever springs back.

EifelRP starts it and it closes with EifelRP. On its own: "Start signal sounds.bat".
  --parent PID     close when that program closes
  --test [CAR]     play a car's click, for example: --test "Mazda MX-5 NA"
  --check          look through sounds.zip and my_sounds for missing or unsuitable files,
                   and put the sounds that are in there now into "Listen to the clicks.html"
"""
from __future__ import annotations

import argparse
import array
import base64
import ctypes
import io
import json
from pathlib import Path
import re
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
DEFAULT_SETTINGS = {"volume": 0.6}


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


class Lever:
    """Follows the signal and the wheel; `step` is True at the moment the lever springs back."""

    def __init__(self) -> None:
        self.side, self.peak = 0, 0

    def step(self, live: bool, left: bool, right: bool, hazard: bool, steer: int) -> bool:
        side = 0 if not live or hazard or left == right else (1 if right else -1)
        before, peak = self.side, self.peak
        if side != before:
            self.side, self.peak = side, 0
        if side:
            self.peak = max(self.peak, steer * side)
        went_off = before != 0 and live and not (left or right or hazard)
        return went_off and peak >= TURNED_AT_LEAST and steer * before <= peak - COMING_BACK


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


class Player:
    def __init__(self) -> None:
        self.folder = Path(tempfile.mkdtemp(prefix="ks_signal_"))
        self.volume, self.stamp = DEFAULT_SETTINGS["volume"], None
        self.takes: dict[str, list[str]] = {}
        self.pack_stamp, self.spare = None, "toyota_gr86"

    def load_settings(self) -> None:
        path = HERE / "settings.json"
        try:
            stamp = path.stat().st_mtime_ns
            if stamp != self.stamp:
                self.stamp = stamp
                self.volume = min(1.0, max(0.0, float(json.loads(path.read_text(encoding="utf-8"))["volume"])))
        except (OSError, ValueError, KeyError, TypeError):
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
                    out.write_bytes(self.louder(source))
                ready.append(out)
        except (OSError, KeyError, zipfile.BadZipFile):
            pass  # being replaced right now, or damaged: the next check tries again
        return ready

    def louder(self, source: bytes) -> bytes:
        try:
            with wave.open(io.BytesIO(source), "rb") as src:
                params, data = src.getparams(), src.readframes(src.getnframes())
        except (wave.Error, EOFError):
            return source
        if params.sampwidth != 2:
            return source  # a 24-bit or other file plays as it is
        samples = array.array("h", data)
        for i, value in enumerate(samples):
            samples[i] = int(value * self.volume)
        out = io.BytesIO()
        with wave.open(out, "wb") as dst:
            dst.setparams(params)
            dst.writeframes(samples.tobytes())
        return out.getvalue()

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


def follow(game, player: Player, cars: Cars, still_wanted) -> None:
    lever, car, sound, ready, next_check, turn = Lever(), None, None, [], 0.0, 0
    while True:
        now = time.monotonic()
        if now >= next_check:
            next_check = now + 1
            if not still_wanted():
                return
            if sound:
                ready = player.prepare(sound, car)
        raw = game.read()
        if raw is None:
            time.sleep(0.5)
            continue
        live, left, right, hazard, steer, name = decode(raw)
        if name and name != car:
            car = name
            sound, why = cars.find(name)
            ready = player.prepare(sound, car) if sound else []
            log(f"{name}: {sound or 'no sound'} ({why})")
        if lever.step(live, left, right, hazard, steer) and ready:
            player.play(ready[turn % len(ready)])
            turn += 1
            log(f"click, {car}")
        time.sleep(CHECK_EVERY)


def check(cars: Cars, player: Player) -> int:
    """Is every car covered, and is each file short, prompt and loud enough? Prints what is not."""
    problems = []

    def look(name: str, data: bytes) -> None:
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
        if start > 30:
            problems.append(f"{name}: starts {start:.0f} ms late")
        if length > 600:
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
    for path in sorted((HERE / "my_sounds").glob("*.wav")):
        look(f"my_sounds/{path.name}", path.read_bytes())
    covered = sum(entry["sound"] in pack for entry in cars.cars)
    print(f"{covered} of {len(cars.cars)} cars have a sound, {sum(map(len, pack.values()))} files in sounds.zip")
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
        return 0
    if not only_one():
        print("Signal sounds are already running.")
        return 0
    log("on")
    try:
        follow(GameData(), player, cars, parent_check(opts.parent))
    except KeyboardInterrupt:
        pass
    log("off")
    return 0


if __name__ == "__main__":
    sys.exit(main())
