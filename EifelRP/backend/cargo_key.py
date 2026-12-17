"""
EifelRP — the game's "Optional Animation" keys, which pick the cargo object. Windows only.

A page in the game can't press a key, so EifelRP does it: it looks up which keys the player gave the
action and presses them the way KS Parking Brake does, as a key on the keyboard. It also notices
when the player presses one, so the count stays right (`KeyWatch`). It looks at these keys only,
changes no file and leaves the game's memory alone. When a press is allowed is decided in
cargo_show.py.
"""

from __future__ import annotations

import ctypes
from pathlib import Path
import sys
import threading
import time
from typing import Callable, Iterator

from backend.ingame_workshop import GAME

KEYS_FILE = GAME / "input_keyboard.keyboardinputconfiguration"
ACTION = 913  # InputAction_Car_Optional_Animation_X_5
GAME_EXE = "assettocorsaevo.exe"
DOWN_SEC, UP_SEC = 0.08, 0.12
PRESS_SEC = DOWN_SEC + UP_SEC
WATCH_SEC = 0.015
# Mouse buttons, Backspace, Tab, Enter, Shift, Ctrl, Alt, Pause, Caps Lock, Escape, Space, Windows, Menu, Num and Scroll Lock
NOT_THESE = {*range(0x01, 0x07), 0x08, 0x09, 0x0D, 0x10, 0x11, 0x12, 0x13, 0x14, 0x1B, 0x20, 0x5B, 0x5C, 0x5D, 0x90, 0x91, *range(0xA0, 0xA6)}


def _varint(data: bytes, at: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        value |= (data[at] & 127) << shift
        shift += 7
        at += 1
        if data[at - 1] < 128:
            return value, at


def _fields(data: bytes) -> Iterator[tuple[int, int | bytes]]:
    """One level of the game's settings format (protobuf)."""
    at = 0
    while at < len(data):
        key, at = _varint(data, at)
        kind = key & 7
        if kind == 0:
            value, at = _varint(data, at)
            yield key >> 3, value
            continue
        size, at = _varint(data, at) if kind == 2 else ({1: 8, 5: 4}[kind], at)
        yield key >> 3, data[at:at + size]
        at += size


def bound_keys(config: bytes) -> dict[int, tuple[int, str]]:
    """Number of the Optional Animation -> (Windows key code, why EifelRP can't press it or "")."""
    found: dict[int, tuple[int, str]] = {}
    users: dict[int, int] = {}
    for field, command in _fields(config):
        if field != 2:
            continue
        parts = dict(_fields(command))
        action, key = dict(_fields(parts.get(1, b""))), int(parts.get(2, 0))
        if not parts.get(3):
            users[key] = users.get(key, 0) + 1
        if action.get(1) != ACTION or not key:
            continue
        why = "needs Ctrl, Shift or Alt" if parts.get(3) else "isn't a key EifelRP can press" if key in NOT_THESE else ""
        found[int(action.get(3, 0))] = (key, why)
    return {n: (key, why or ("does something else in the game too" if users[key] > 1 else "")) for n, (key, why) in found.items()}


def key_name(key: int) -> str:
    """What is printed on the key."""
    if 0x70 <= key <= 0x87:
        return f"F{key - 0x6F}"
    if 0x60 <= key <= 0x69:
        return f"Num {key - 0x60}"
    if 0x30 <= key <= 0x5A:
        return chr(key)
    if sys.platform == "win32":
        letter = ctypes.WinDLL("user32").MapVirtualKeyW(key, 2) & 0xFFFF
        if letter > 32:
            return chr(letter)
    return f"key {key}"


def send_key(key: int, down: bool) -> None:
    """Sends the key as a key on the keyboard (scan code), which is what the game listens to."""
    user = ctypes.WinDLL("user32", use_last_error=True)
    scan = user.MapVirtualKeyW(key, 4)  # 0xE0.. for the arrows and their neighbors

    class Key(ctypes.Structure):
        _fields_ = [("vk", ctypes.c_ushort), ("scan", ctypes.c_ushort), ("flags", ctypes.c_uint32),
                    ("time", ctypes.c_uint32), ("extra", ctypes.c_size_t)]

    class Body(ctypes.Union):
        _fields_ = [("key", Key), ("size", ctypes.c_byte * 32)]

    class Input(ctypes.Structure):
        _fields_ = [("type", ctypes.c_uint32), ("body", Body)]

    event = Input(type=1)
    event.body.key = Key(0, scan & 0xFF, 0x8 | (0 if down else 0x2) | (0x1 if scan >> 8 == 0xE0 else 0), 0, 0)
    if not user.SendInput(1, ctypes.byref(event), ctypes.sizeof(Input)):
        raise ctypes.WinError(ctypes.get_last_error())


def press(key: int, send: Callable[[int, bool], None] = send_key, sleep: Callable[[float], None] = time.sleep) -> None:
    send(key, True)
    try:
        sleep(DOWN_SEC)
    finally:
        send(key, False)
    sleep(UP_SEC)


def game_in_front() -> bool:
    if sys.platform != "win32":
        return False
    user, kernel = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    user.GetForegroundWindow.restype = kernel.OpenProcess.restype = ctypes.c_void_p
    user.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    kernel.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_void_p]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    window, pid = user.GetForegroundWindow(), ctypes.c_uint32()
    if not window:
        return False
    user.GetWindowThreadProcessId(window, ctypes.byref(pid))
    handle = kernel.OpenProcess(0x1000, False, pid.value)  # only its name
    if not handle:
        return False
    path, size = ctypes.create_unicode_buffer(1024), ctypes.c_uint32(1024)
    kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size))
    kernel.CloseHandle(handle)
    return path.value.lower().endswith("\\" + GAME_EXE)


class KeyWatch:
    """Tells `pressed(number)` when the player presses one of the keys. `keys` can change at any time."""

    def __init__(self, pressed: Callable[[int], None]) -> None:
        self.pressed = pressed
        self.keys: dict[int, int] = {}  # number -> key code; empty: look at nothing
        self._down: set[int] = set()
        self._stop: threading.Event | None = None

    def start(self) -> None:
        if self._stop is None and sys.platform == "win32":
            self._stop = threading.Event()
            threading.Thread(target=self._run, args=(self._stop,), name="eifel-cargo-keys", daemon=True).start()

    def stop(self) -> None:
        if self._stop is not None:
            self._stop.set()
            self._stop = None

    def look(self, is_down: Callable[[int], bool]) -> None:
        for number, key in list(self.keys.items()):
            down = is_down(key)
            if down and key not in self._down:
                self.pressed(number)
            (self._down.add if down else self._down.discard)(key)

    def _run(self, stop: threading.Event) -> None:
        state = ctypes.WinDLL("user32").GetAsyncKeyState
        state.restype = ctypes.c_short
        while not stop.wait(WATCH_SEC if self.keys else 0.5):
            self.look(lambda key: bool(state(key) & 0x8000))
