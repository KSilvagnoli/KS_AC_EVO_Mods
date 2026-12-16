"""
Presses the game's "Optional Animation 1" key when the KS Cargo Test app asks for it. For the test
in research/cargo_without_swap.md; without this you can press the key yourself.

    python tools/cargo_key.py

The app can't press keys, so it writes "KSCARGO key 3 times, ..." into the game's log. This reads the
log, looks up which key you gave that action, and presses it, the way KS Parking Brake does. It only
does so in single player, standing still, with the game in front, and only for a line written while it
runs. It changes no file and leaves the game's memory alone. Close it with Ctrl+C.
"""

from __future__ import annotations

import ctypes
from pathlib import Path
import re
import sys
import time
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_cargo import fields  # noqa: E402
from backend.ingame_workshop import GAME, LOG_DIR  # noqa: E402
from backend.real_weight import STILL_KMH, SessionLog  # noqa: E402

KEYS_FILE = GAME / "input_keyboard.keyboardinputconfiguration"
ACTION = 913  # InputAction_Car_Optional_Animation_X_5
NUMBER = 1  # the first of the five
GAME_EXE = "assettocorsaevo.exe"
ORDER = re.compile(rb"KSCARGO key (\d+) times")
MOST = 20  # presses; more than that is not an order from our app
DOWN_SEC, UP_SEC, LOOK_SEC = 0.08, 0.12, 0.1


def bound_key(config: bytes) -> tuple[int | None, str]:
    """(Windows key code, "") or (None, why not). Only letters, digits and F keys without Ctrl, Shift or Alt."""
    for field, _, command, *_ in fields(config):
        if field != 2:
            continue
        parts = {f: v for f, _, v, *_ in fields(command)}
        action = {f: v for f, _, v, *_ in fields(parts.get(1, b""))}
        if action.get(1) != ACTION or action.get(3) != NUMBER:
            continue
        key = parts.get(2, 0)
        if parts.get(3):
            return None, "the key needs Ctrl, Shift or Alt: choose one without"
        if not (0x30 <= key <= 0x39 or 0x41 <= key <= 0x5A or 0x70 <= key <= 0x87):
            return None, "choose a letter, a digit or an F key"
        return key, ""
    return None, "no key is set for Optional Animation 1"


class Orders(SessionLog):
    """The app's orders from the game's log. What was there before the first look doesn't count."""

    lines = b""
    looked = False

    def _new_lines(self) -> bytes:
        self.lines = super()._new_lines()
        return self.lines

    def next(self) -> int:
        """How many presses were asked for since the last look; the last order counts."""
        self.look()
        found = ORDER.findall(self.lines) if self.looked else []
        self.looked = True
        return int(found[-1]) if found else 0


def refusal(single: bool | None, frame: dict[str, Any], in_front: bool) -> str:
    if single is not True:
        return "not single player"
    if not frame.get("physics_valid"):
        return "the game isn't running or is paused"
    if abs(float((frame.get("car") or {}).get("speed_kmh") or 0.0)) >= STILL_KMH:
        return "moving"
    return "" if in_front else "the game isn't in front"


def press(times: int, send: Callable[[bool], None], why_not: Callable[[], str], sleep: Callable[[float], None] = time.sleep) -> str:
    """Presses the key `times` times, looking again before each one."""
    for done in range(times):
        why = why_not()
        if why:
            return f"stopped after {done} of {times}: {why}"
        send(True)
        try:
            sleep(DOWN_SEC)
        finally:
            send(False)
        sleep(UP_SEC)
    return f"pressed {times} times"


def keyboard(key: int) -> Callable[[bool], None]:
    """Sends the key as a key on the keyboard (scan code), which is what the game listens to."""
    user = ctypes.WinDLL("user32", use_last_error=True)
    scan = user.MapVirtualKeyW(key, 0)

    class Key(ctypes.Structure):
        _fields_ = [("vk", ctypes.c_ushort), ("scan", ctypes.c_ushort), ("flags", ctypes.c_uint32),
                    ("time", ctypes.c_uint32), ("extra", ctypes.c_size_t)]

    class Body(ctypes.Union):
        _fields_ = [("key", Key), ("size", ctypes.c_byte * 32)]

    class Input(ctypes.Structure):
        _fields_ = [("type", ctypes.c_uint32), ("body", Body)]

    def send(down: bool) -> None:
        event = Input(type=1)
        event.body.key = Key(0, scan, 0x8 | (0 if down else 0x2), 0, 0)
        user.SendInput(1, ctypes.byref(event), ctypes.sizeof(Input))

    return send


def game_in_front() -> bool:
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


def main() -> int:
    from backend.telemetry import ACEvoTelemetryReader

    try:
        key, why = bound_key(KEYS_FILE.read_bytes())
    except (OSError, ValueError, IndexError) as problem:
        key, why = None, str(problem)
    if key is None:
        print(f"Can't press anything: {why}. Set it in the game under Controls, then start this again.")
        return 1
    reader, orders, send = ACEvoTelemetryReader(), Orders(LOG_DIR), keyboard(key)
    print("Waiting for KS Cargo Test. Close with Ctrl+C.", flush=True)
    try:
        while True:
            reader.read()  # it needs regular looks to know that the game is running
            times = orders.next()
            if times > MOST:
                print(f"ignored: {times} presses is too many", flush=True)
            elif times:
                print(time.strftime("%H:%M:%S ") + press(times, send, lambda: refusal(orders.single, reader.read(), game_in_front())), flush=True)
            time.sleep(LOOK_SEC)
    except KeyboardInterrupt:
        return 0
    finally:
        reader.close()


if __name__ == "__main__":
    raise SystemExit(main())
