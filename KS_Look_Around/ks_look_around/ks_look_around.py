"""
KS Look Around: turn your head with the mouse in Assetto Corsa EVO.

Hold the right mouse button and move the mouse to look around. Let go and the view stays there.
Double-click the same button and it goes back to your own seat and view settings.

How it works: the game supports TrackIR head tracking. NPClient64.dll in this folder is a small plug-in
for that; this program watches the mouse and tells the plug-in how far the head is turned. The game
finds the plug-in through one value in the Windows registry of your user account. `--prepare` sets it
right before the game starts, and it is put back as soon as the game has the plug-in, so head tracking
in other games is not touched.

with_game.py starts all this together with the game. The settings are in the game's side menu.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import mmap
from pathlib import Path
import re
import struct
import sys
import time

VERSION = "1.0.2"
HERE = Path(__file__).resolve().parent
LOGS = Path.home() / "Saved Games" / "ACE" / "Logs"
SETTINGS, STATE, PLUGIN = HERE / "settings.json", HERE / "registry_before.json", HERE / "NPClient64.dll"
REG_KEY, REG_NAME = r"Software\NaturalPoint\NATURALPOINT\NPClient Location", "Path"
MAP_NAME, MAP_SIZE = "Local\\acevo_pmf_graphics", 3200
LIVE, OFF_STATUS, OFF_CAR = 2, 4, 3086
GAME_EXE = "assettocorsaevo.exe"
BOARD_NAME, BOARD_SIZE, LAYOUT = "Local\\KS_LookAround", 64, 1
FROM_GAME = re.compile(rb"KSLOOK (\{.*\})")
ASKED_ENOUGH = 200  # pictures drawn with the plug-in: then the game surely has it

DEFAULTS = {"on": True, "button": "right", "speed": 100, "smooth": 60, "spring": False, "flip_x": False, "flip_y": False}
BUTTONS = {"right": 0x02, "middle": 0x04, "side": 0x05, "side2": 0x06}
DEGREES_PER_STEP = 0.06  # one step of the mouse at speed 100
FARTHEST, HIGHEST = 165.0, 75.0
STARTS_AFTER = 6  # steps: a plain click does not move the view
RETURN_MS, RETURN_FOR = 130, 1.2


def log(text: str) -> None:
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + text
    if sys.stdout:
        print(line, flush=True)
    try:
        path = HERE / "log.txt"
        fresh = not path.exists() or path.stat().st_size > 200_000
        with open(path, "w" if fresh else "a", encoding="utf-8") as out:
            out.write(line + "\n")
    except OSError:
        pass


# ---- the registry value that tells the game where the plug-in is ---------------------------------------


def read_place() -> str | None:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY) as key:
            return str(winreg.QueryValueEx(key, REG_NAME)[0])
    except OSError:
        return None


def write_place(value: str | None) -> None:
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_KEY) as key:
        if value is None:
            try:
                winreg.DeleteValue(key, REG_NAME)
            except FileNotFoundError:
                pass
        else:
            winreg.SetValueEx(key, REG_NAME, 0, winreg.REG_SZ, value)


def our_place() -> str:
    """This folder, written so the game can read it: it only understands plain letters."""
    path = str(HERE)
    if not path.isascii():
        short = ctypes.create_unicode_buffer(1024)
        if ctypes.WinDLL("kernel32").GetShortPathNameW(path, short, 1024):
            path = short.value
    return path + "\\"


def prepare() -> int:
    ours, now = our_place(), read_place()
    if not PLUGIN.is_file():
        log("NPClient64.dll is missing in this folder, so the view cannot turn. Copy the mod again.")
        return 1
    if not ours.isascii():
        log(f"the game cannot open a folder with these letters in its name: {HERE}")
        return 1
    if now != ours:
        STATE.write_text(json.dumps({"before": now}), encoding="utf-8")
        write_place(ours)
    return 0


def restore() -> bool:
    """Put back what was there before, unless another program wrote its own place since."""
    try:
        before = json.loads(STATE.read_text(encoding="utf-8"))["before"]
    except FileNotFoundError:
        return False
    except (OSError, KeyError, TypeError, ValueError):
        before = None
    if read_place() == our_place():
        write_place(before if isinstance(before, str) else None)
    STATE.unlink(missing_ok=True)
    return True


# ---- what the mouse means ------------------------------------------------------------------------------


class View:
    """Where the head is turned. `step` gets what the mouse did since the last call."""

    def __init__(self, settings: dict, double_click: float = 0.5) -> None:
        self.settings, self.double_click = settings, double_click
        self.left = self.up = 0.0
        self.held = self.turning = self.spent = False
        self.travel, self.clicked, self.returning = 0, -9.0, 0.0

    def center(self, now: float) -> None:
        self.left = self.up = 0.0
        self.returning = now + RETURN_FOR

    def step(self, now: float, may: bool, down: bool, dx: int, dy: int) -> str | None:
        """Returns "turned" when a turn ends and "centered" on a double click."""
        if not (may and down):
            let_go, self.held = self.held, False
            turned, self.turning = self.turning, False
            if not let_go:
                return None
            if not may or turned or self.spent:
                self.clicked = -9.0  # only two plain clicks make a double click
            if turned and self.settings["spring"]:
                self.center(now)
            return "turned" if turned else None
        if not self.held:
            self.held, self.travel, self.spent = True, 0, now - self.clicked <= self.double_click
            self.clicked = now
            if self.spent:
                self.center(now)
                return "centered"
            return None
        if self.spent:
            return None
        self.travel += abs(dx) + abs(dy)
        if not self.turning and self.travel < STARTS_AFTER:
            return None
        self.turning, self.returning = True, 0.0
        each = DEGREES_PER_STEP * self.settings["speed"] / 100
        self.left -= dx * each * (-1 if self.settings["flip_x"] else 1)
        self.up -= dy * each * (-1 if self.settings["flip_y"] else 1)
        self.left = max(-FARTHEST, min(FARTHEST, self.left))
        self.up = max(-HIGHEST, min(HIGHEST, self.up))
        return None

    def smooth(self, now: float) -> float:
        return max(RETURN_MS, self.settings["smooth"]) if now < self.returning else self.settings["smooth"]


def clean(said: dict, old: dict) -> dict:
    """Settings from a file or the game, with everything odd left out."""
    new = dict(old)
    for key in ("on", "spring", "flip_x", "flip_y"):
        if isinstance(said.get(key), bool):
            new[key] = said[key]
    if said.get("button") in BUTTONS:
        new["button"] = said["button"]
    for key, low, high in (("speed", 5, 500), ("smooth", 0, 500)):
        if isinstance(said.get(key), (int, float)) and not isinstance(said[key], bool) and said[key] == said[key]:
            new[key] = max(low, min(high, said[key]))
    return new


def load_settings() -> dict:
    try:
        said = json.loads(SETTINGS.read_text(encoding="utf-8"))
        return clean(said if isinstance(said, dict) else {}, DEFAULTS)
    except (OSError, ValueError):
        return dict(DEFAULTS)


class SideMenu:
    """Picks up what the mod's page in the game writes to the game's log."""

    def __init__(self, folder: Path = LOGS) -> None:
        self.folder, self.path, self.at = folder, None, 0

    def news(self) -> dict | None:
        try:
            path = max(self.folder.glob("log-*.txt"), key=lambda p: p.name, default=None)
            if path is None:
                return None
            if path != self.path:
                self.path, self.at = path, 0
            if path.stat().st_size <= self.at:
                return None
            with open(path, "rb") as log_file:
                log_file.seek(self.at)
                data = log_file.read()
        except OSError:
            return None
        end = data.rfind(b"\n") + 1  # a half-written line waits for the next time
        self.at += end
        found = FROM_GAME.findall(data[:end])
        try:
            said = json.loads(found[-1]) if found else None
            return said if isinstance(said, dict) else None
        except ValueError:
            return None


# ---- Windows -------------------------------------------------------------------------------------------


class Point(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class Rect(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class Message(ctypes.Structure):
    _fields_ = [("window", ctypes.c_void_p), ("message", ctypes.c_uint), ("wparam", ctypes.c_size_t),
                ("lparam", ctypes.c_ssize_t), ("time", ctypes.c_uint32), ("at", Point), ("private", ctypes.c_uint32)]


class RawDevice(ctypes.Structure):
    _fields_ = [("page", ctypes.c_ushort), ("usage", ctypes.c_ushort), ("flags", ctypes.c_uint32), ("window", ctypes.c_void_p)]


class Mouse:
    """The button, and how far the mouse itself moved. The pointer stays where it was while you look around."""

    WM_INPUT, RID_INPUT, HEADER = 0xFF, 0x10000003, 24

    def __init__(self) -> None:
        user = self.user = ctypes.WinDLL("user32", use_last_error=True)
        user.GetAsyncKeyState.restype = ctypes.c_short
        user.CreateWindowExW.restype = ctypes.c_void_p
        user.CreateWindowExW.argtypes = [ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_int,
                                         ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                                         ctypes.c_void_p, ctypes.c_void_p]
        user.PeekMessageW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint]
        user.DispatchMessageW.argtypes = [ctypes.c_void_p]
        user.DispatchMessageW.restype = ctypes.c_ssize_t
        user.GetRawInputData.argtypes = [ctypes.c_ssize_t, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
        user.RegisterRawInputDevices.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint]
        user.GetForegroundWindow.restype = ctypes.c_void_p
        user.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        try:
            user.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            user.SetProcessDpiAwarenessContext(-4)  # real pixels on every screen
        except (AttributeError, OSError):
            user.SetProcessDPIAware()
        self.window = user.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, -3, None, None, None)  # receives messages only
        self.start, self.anchor, self.last, self.raw_works = None, None, None, False

    def down(self, button: str) -> bool:
        key = BUTTONS[button]
        if key == 2 and self.user.GetSystemMetrics(23):
            key = 1  # buttons swapped for the left hand
        return bool(self.user.GetAsyncKeyState(key) & 0x8000)

    def listen(self, on: bool) -> bool:
        device = RawDevice(1, 2, 0x100 if on else 0x1, self.window if on else None)
        return bool(self.user.RegisterRawInputDevices(ctypes.byref(device), 1, ctypes.sizeof(device)))

    def raw(self) -> tuple[int, int]:
        message, x, y = Message(), 0, 0
        data, size = ctypes.create_string_buffer(64), ctypes.c_uint()
        while self.user.PeekMessageW(ctypes.byref(message), self.window, self.WM_INPUT, self.WM_INPUT, 1):
            size.value = 64
            got = self.user.GetRawInputData(message.lparam, self.RID_INPUT, data, ctypes.byref(size), self.HEADER)
            if 48 <= got <= 64 and struct.unpack_from("<I", data, 0)[0] == 0:
                flags, dx, dy = struct.unpack_from("<H10x2i", data, self.HEADER)
                if not flags & 1:  # positions instead of steps: remote control, virtual machines
                    x, y = x + dx, y + dy
            self.user.DispatchMessageW(ctypes.byref(message))
        self.raw_works = self.raw_works or bool(x or y)
        return x, y

    def grab(self) -> None:
        at, box = Point(), Rect()
        self.user.GetCursorPos(ctypes.byref(at))
        self.start, x, y = (at.x, at.y), at.x, at.y
        if self.user.GetWindowRect(self.user.GetForegroundWindow(), ctypes.byref(box)):
            x = max(box.left + 60, min(box.right - 60, x))
            y = max(box.top + 60, min(box.bottom - 60, y))
        self.anchor, self.last = (x, y), self.start
        self.listen(True)

    def moved(self) -> tuple[int, int]:
        """Steps of the mouse since the last call; of the pointer when Windows does not tell those."""
        steps, at = self.raw(), Point()
        self.user.GetCursorPos(ctypes.byref(at))
        shift = at.x - self.last[0], at.y - self.last[1]
        self.last = at.x, at.y
        return steps if self.raw_works else shift

    def hold(self) -> None:
        """Keep the pointer in place: it would run off the screen otherwise."""
        if self.last != self.anchor:
            self.user.SetCursorPos(*self.anchor)
            self.last = self.anchor

    def let_go(self, turned: bool) -> None:
        self.listen(False)
        self.raw()
        if turned:
            self.user.SetCursorPos(*self.start)
        self.start = self.anchor = None


class Front:
    """Is the game the window in front?"""

    def __init__(self) -> None:
        self.user, self.k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
        self.user.GetForegroundWindow.restype = ctypes.c_void_p
        self.user.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.k.OpenProcess.restype = ctypes.c_void_p
        self.k.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_void_p]
        self.k.CloseHandle.argtypes = [ctypes.c_void_p]
        self.window, self.answer = None, False

    def now(self) -> bool:
        window = self.user.GetForegroundWindow()
        if window != self.window:
            self.window, self.answer = window, bool(window) and self.is_game(window)
        return self.answer

    def is_game(self, window: int) -> bool:
        pid = ctypes.c_uint32()
        self.user.GetWindowThreadProcessId(window, ctypes.byref(pid))
        handle = self.k.OpenProcess(0x1000, False, pid.value)
        if not handle:
            return False
        path, size = ctypes.create_unicode_buffer(1024), ctypes.c_uint32(1024)
        self.k.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size))
        self.k.CloseHandle(handle)
        return path.value.lower().endswith("\\" + GAME_EXE)


class GameData:
    """Read-only view of what the game publishes for dashboards: is the player driving, and which car."""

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

    def read(self) -> tuple[bool, str] | None:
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
        car = raw[OFF_CAR:OFF_CAR + 33].split(b"\0")[0].decode("utf-8", "replace")
        return struct.unpack_from("<i", raw, OFF_STATUS)[0] == LIVE, car


class Board:
    """The block of memory the plug-in reads. Its layout is in source/NPClient64.c."""

    def __init__(self) -> None:
        self.memory = mmap.mmap(-1, BOARD_SIZE, tagname=BOARD_NAME)
        self.tick = ctypes.WinDLL("kernel32").GetTickCount
        self.tick.restype = ctypes.c_uint32

    def show(self, left: float, up: float, smooth: float) -> None:
        self.memory[8:20] = struct.pack("<3f", left, up, smooth)
        self.memory[:8] = struct.pack("<2I", LAYOUT, self.tick())

    def plugin(self) -> tuple[int, int]:
        """The process that has the plug-in (0 for none) and how often it asked for the view."""
        return struct.unpack("<2I", self.memory[20:28])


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
    k.CreateMutexW(None, False, "KS_Look_Around")
    return ctypes.get_last_error() != 183


def direction(view: View) -> str:
    def part(angle: float, plus: str, minus: str) -> str:
        return f"{abs(angle):.0f} {plus if angle >= 0 else minus}"

    return part(view.left, "left", "right") + ", " + part(view.up, "up", "down")


# ---- the loop ------------------------------------------------------------------------------------------


def follow(game, front, mouse, board, menu, still_wanted) -> None:
    settings = load_settings()
    view = View(settings, mouse.user.GetDoubleClickTime() / 1000)
    next_check = 0.0
    car, loaded, given_back, live_since, told = None, 0, False, None, False
    log(f"settings: {json.dumps(settings)}")
    while True:
        now = time.monotonic()
        data = game.read()
        live = bool(data and data[0])
        if now >= next_check:
            next_check = now + 1
            if not still_wanted():
                return
            news = menu.news()
            if news and (new := clean(news, settings)) != settings:
                settings.update(new)
                log(f"settings: {json.dumps(settings)}")
                SETTINGS.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
                if not settings["on"]:
                    view.center(now)
            pid, asked = board.plugin()
            if pid and pid != loaded:
                loaded = pid
                log("the game has loaded the plug-in")
            if loaded and not given_back and asked >= ASKED_ENOUGH:
                given_back = True
                if restore():
                    log("the place for head tracking in the registry is back to what it was")
            live_since = (live_since or now) if live else None
            if live and not loaded and not told and now - live_since > 20:
                told = True
                log("the game has not loaded the plug-in, so the view cannot turn. Start the game through Steam with "
                    "the launch options from the README.")
        if live and data[1] and data[1] != car:
            if car and (view.left or view.up):
                view.center(now)  # a new car starts with your own view
            car = data[1]
        may = live and settings["on"] and front.now()
        down = may and mouse.down(settings["button"])
        dx = dy = 0
        if down and not view.held:
            mouse.grab()
        elif view.held and mouse.anchor:
            dx, dy = mouse.moved()
        was_turning, looked = view.turning, direction(view)
        what = view.step(now, may, down, dx, dy)
        if view.turning:
            mouse.hold()
        if mouse.anchor and not view.held:
            mouse.let_go(was_turning)
        board.show(view.left, view.up, view.smooth(now))
        if what == "centered":
            log("back to your own view")
        elif what == "turned":
            log(f"looking {looked}" + (", then straight again" if settings["spring"] else ""))
        time.sleep(0.004 if view.held else 0.01 if live else 0.25)


def main() -> int:
    args = argparse.ArgumentParser()
    args.add_argument("--parent", type=int, help="close when that program closes")
    args.add_argument("--prepare", action="store_true", help="before the game starts: show it the plug-in")
    args.add_argument("--restore", action="store_true", help="put the registry value back")
    opts = args.parse_args()
    if opts.prepare:
        return prepare()
    if opts.restore:
        restore()
        return 0
    if not only_one():
        log("already running, so this second one stops")
        return 0
    log(f"on, version {VERSION}")
    board = Board()
    try:
        follow(GameData(), Front(), Mouse(), board, SideMenu(), parent_check(opts.parent))
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        log(f"stopped by an error: {type(exc).__name__}: {exc}")
        raise
    finally:
        board.show(0.0, 0.0, RETURN_MS)
        restore()
    log("off")
    return 0


if __name__ == "__main__":
    sys.exit(main())
