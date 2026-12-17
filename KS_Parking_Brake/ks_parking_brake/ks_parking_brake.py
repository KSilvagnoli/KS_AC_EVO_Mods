"""
KS Parking Brake: makes the handbrake key stay on in Assetto Corsa EVO.

The game only offers a handbrake you hold. With this running, tap the key when standing still and
the brake stays on; tap it again to release it. While driving the key works as before, so a
handbrake turn is not left dragging.

It works from outside the game: when you let go of the key, it presses the same key again for you.
KS Car Sounds starts it together with the game and closes it afterwards. On its own:
"Start parking brake.bat".
"""
from __future__ import annotations

import argparse
import ctypes
import json
import mmap
from pathlib import Path
import struct
import sys
import time

HERE = Path(__file__).resolve().parent
KEYS_FILE = Path.home() / "Saved Games" / "ACE" / "input_keyboard.keyboardinputconfiguration"
HANDBRAKE_ACTION = 104  # InputAction_Car_Handbrake
SPACE = 0x20
MAP_NAME, MAP_SIZE = "Local\\acevo_pmf_graphics", 3200
LIVE = 2
OFF_STATUS, OFF_SPEED, OFF_HANDBRAKE, OFF_CAR = 4, 58, 84, 3086
GAME_EXE = "assettocorsaevo.exe"
PHONE_TITLE = "EifelOS_Overlay_Host"
BOARD_NAME, BOARD_SIZE = "Local\\KS_Parking_Brake_Board", 4  # not the name of the lock in only_one()
CHECK_EVERY = 0.008
DEFAULTS = {"standing_still_below_kmh": 8}


def varint(data: bytes, i: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        value |= (data[i] & 127) << shift
        shift += 7
        i += 1
        if data[i - 1] < 128:
            return value, i


def fields(data: bytes) -> list[tuple[int, object]]:
    """One level of the game's settings format (protobuf)."""
    i, out = 0, []
    while i < len(data):
        key, i = varint(data, i)
        kind = key & 7
        if kind == 0:
            value, i = varint(data, i)
        elif kind == 2:
            size, i = varint(data, i)
            value, i = data[i:i + size], i + size
        else:
            size = 4 if kind == 5 else 8
            value, i = data[i:i + size], i + size
        out.append((key >> 3, value))
    return out


def handbrake_key(path: Path = KEYS_FILE) -> int | None:
    """The key the game has for the handbrake; None when it has none."""
    try:
        for field, binding in fields(path.read_bytes()):
            if field != 2:
                continue
            parts = dict(fields(binding))
            if dict(fields(parts.get(1, b""))).get(1) == HANDBRAKE_ACTION:
                return parts.get(2)
    except (OSError, IndexError, TypeError, ValueError):
        return SPACE
    return None


class Latch:
    """Decides when to press the key for the user. `step` returns "press", "release" or None."""

    def __init__(self, still_below: float) -> None:
        self.still_below = still_below
        self.on = False
        self.down_before = False
        self.braked = False
        self.back = False  # the key has to be pressed again when the game has the keyboard again

    def step(self, focus: str, live: bool, down: bool, brake: float, speed: float) -> str | None:
        """focus: "game", "phone" (the EifelRP window) or "other"."""
        driving = focus == "game" and live
        if self.on and not driving:
            # the brake stays on while you use the phone or a menu; other programs get the key back
            self.down_before, self.braked, self.back = False, False, True
            return "release" if focus == "other" and down else None
        if self.on and self.back:
            self.back, self.down_before = False, True
            return "press"
        if not driving:
            self.down_before, self.braked = False, False
            return None
        if down:
            self.braked = self.braked or brake > 0.1
        let_go = self.down_before and not down
        self.down_before = down
        if not let_go:
            return None
        if self.on:
            self.on = False
            return None
        standing, braked, self.braked = speed <= self.still_below, self.braked, False
        if standing and braked:
            self.on, self.down_before = True, True
            return "press"
        return None


class LeverSound:
    """Follows the lever as a driver would hear it. `step` returns (pulled up, worth a sound).

    It goes up the moment the brake takes hold while standing, not when the key is let go, and down
    when the brake is let off. The handbrake used while driving, menus and the phone stay silent.
    """

    def __init__(self) -> None:
        self.up = self.down_before = self.standing = False

    def step(self, driving: bool, down: bool, brake: float, speed: float, still_below: float, latched: bool) -> tuple[bool, bool]:
        if driving and down and not self.down_before:
            self.standing = speed <= still_below
        self.down_before = driving and down
        was_up = self.up
        self.up = latched or (driving and down and (was_up or (self.standing and brake > 0.1)))
        return self.up, driving and self.up != was_up


class Board:
    """One number the sound mod reads: times the lever was heard, doubled, plus 1 while it is up."""

    def __init__(self) -> None:
        try:
            self.memory = mmap.mmap(-1, BOARD_SIZE, tagname=BOARD_NAME)
        except (OSError, TypeError, ValueError) as exc:
            self.memory = None  # the brake works without the sounds
            log(f"the sound mod cannot hear the lever: {exc}")
        self.times = struct.unpack("<I", self.memory[:4])[0] // 2 if self.memory else 0
        self.show(False, False)

    def show(self, up: bool, heard: bool) -> None:
        self.times = (self.times + heard) % 0x7FFFFFFF
        if self.memory:
            self.memory[:4] = struct.pack("<I", self.times * 2 + up)


class Keyboard:
    def __init__(self, key: int) -> None:
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        self.user.GetAsyncKeyState.restype = ctypes.c_short
        self.key = key
        self.scan = self.user.MapVirtualKeyW(key, 0)

    def down(self) -> bool:
        return bool(self.user.GetAsyncKeyState(self.key) & 0x8000)

    def send(self, press: bool) -> None:
        class Key(ctypes.Structure):
            _fields_ = [("vk", ctypes.c_ushort), ("scan", ctypes.c_ushort), ("flags", ctypes.c_uint32), ("time", ctypes.c_uint32), ("extra", ctypes.c_size_t)]

        class Input(ctypes.Structure):
            class Body(ctypes.Union):
                _fields_ = [("key", Key), ("size", ctypes.c_byte * 32)]

            _fields_ = [("type", ctypes.c_uint32), ("body", Body)]

        event = Input(type=1)
        event.body.key = Key(0, self.scan, 0x8 | (0 if press else 0x2), 0, 0)
        self.user.SendInput(1, ctypes.byref(event), ctypes.sizeof(Input))


class Focus:
    def __init__(self) -> None:
        self.user, self.k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
        self.user.GetForegroundWindow.restype = ctypes.c_void_p
        self.user.GetAncestor.restype = ctypes.c_void_p
        self.user.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        self.user.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
        self.user.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.k.OpenProcess.restype = ctypes.c_void_p
        self.k.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_void_p]
        self.k.CloseHandle.argtypes = [ctypes.c_void_p]
        self.window, self.answer = None, "other"

    def now(self) -> str:
        window = self.user.GetForegroundWindow()
        if window != self.window:
            self.window, self.answer = window, self.identify(window) if window else "other"
        return self.answer

    def identify(self, window: int) -> str:
        text = ctypes.create_unicode_buffer(200)
        self.user.GetWindowTextW(self.user.GetAncestor(window, 3) or window, text, 200)
        if text.value == PHONE_TITLE:
            return "phone"
        pid = ctypes.c_uint32()
        self.user.GetWindowThreadProcessId(window, ctypes.byref(pid))
        handle = self.k.OpenProcess(0x1000, False, pid.value)
        if not handle:
            return "other"
        path, size = ctypes.create_unicode_buffer(1024), ctypes.c_uint32(1024)
        self.k.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size))
        self.k.CloseHandle(handle)
        return "game" if path.value.lower().endswith("\\" + GAME_EXE) else "other"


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
        elif now - self.moved > 5:
            self.close()
            return None
        return raw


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


def decode(raw: bytes) -> tuple[bool, float, float]:
    return (
        struct.unpack_from("<i", raw, OFF_STATUS)[0] == LIVE,
        struct.unpack_from("<f", raw, OFF_HANDBRAKE)[0],
        abs(struct.unpack_from("<h", raw, OFF_SPEED)[0]),
    )


def follow(game, focus, still_below: float, still_wanted, board) -> None:
    latch, keyboard, next_check, check_at, watching = Latch(still_below), None, 0.0, 0.0, False
    lever, shown = LeverSound(), False
    try:
        while True:
            now = time.monotonic()
            if now >= next_check:
                next_check = now + (1 if watching else 5)
                if not still_wanted():
                    return
                key = handbrake_key()
                if not latch.on and (keyboard.key if keyboard else 0) != key:
                    keyboard = Keyboard(key) if key else None
                    log(f"handbrake key: {key if key else 'none set in the game, so there is nothing to keep on'}")
            if keyboard is None:
                time.sleep(0.5)
                continue
            raw = game.read()
            watching = bool(raw) or latch.on
            live, brake, speed = decode(raw) if raw else (False, 0.0, 0.0)
            was_on, window, down = latch.on, focus.now(), keyboard.down()
            action = latch.step(window, live, down, brake, speed)
            if action:
                keyboard.send(action == "press")
            if latch.on != was_on:
                log("on" if latch.on else "off")
                check_at = now + 0.6 if latch.on else 0.0
            if check_at and window != "game":
                check_at = now + 0.6  # the brake lets go while another window has the keyboard
            if check_at and now >= check_at:
                check_at = 0.0
                if latch.on and live and brake < 0.1:
                    latch.on = False
                    log("the game did not take the key press, so the brake did not stay on")
                    lever.up = False
            up, heard = lever.step(window == "game" and live, down, brake, speed, still_below, latch.on)
            if heard or up != shown:
                board.show(up, heard)
                shown = up
            time.sleep(CHECK_EVERY if live else 0.05 if watching else 1)
    finally:
        if keyboard and latch.on:
            keyboard.send(False)
        board.show(False, False)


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
    k.CreateMutexW(None, False, "KS_Parking_Brake")
    return ctypes.get_last_error() != 183


def main() -> int:
    args = argparse.ArgumentParser()
    args.add_argument("--parent", type=int, help="close when that program closes")
    opts = args.parse_args()
    if not only_one():
        print("The parking brake helper is already running.")
        return 0
    settings = dict(DEFAULTS)
    try:
        settings.update(json.loads((HERE / "settings.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    log("started")
    try:
        follow(GameData(), Focus(), float(settings["standing_still_below_kmh"]), parent_check(opts.parent), Board())
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
