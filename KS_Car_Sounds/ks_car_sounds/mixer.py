"""
Plays any number of sounds at once for KS Car Sounds, each with its own volume, fades, loop and pitch.

It uses XAudio2, the sound engine that comes with Windows 10 and 11, so there is nothing to install.
Windows does the mixing; this file only says what to play. Should XAudio2 not start, sounds play the
simple Windows way instead: one at a time and without loops.

    mixer = Mixer(log)
    voice = mixer.play(clip, volume=0.6)
    fan = mixer.play(loop_clip, volume=0.3, loop=True, fade_in=0.5)
    fan.volume(0.1, over=2)     fan.pitch(1.2)     fan.stop(fade=1)
    mixer.tick()                # call this often: it moves the fades and clears finished sounds
"""
from __future__ import annotations

import array
import ctypes
from ctypes import POINTER, byref, c_float, c_int32, c_uint8, c_uint16, c_uint32, c_uint64, c_void_p, c_wchar_p
import io
import math
from pathlib import Path
import tempfile
import time
import wave

AT_ONCE = 32  # more than this and the oldest single sound makes room
RETRY = 10  # seconds between tries when there is no sound device
STUCK = 1.5  # seconds without progress before the engine counts as lost (a device that went away)
LEAD_IN = 0.02  # seconds of silence before a fade-in, so its first moment is quiet for certain
FOREVER, GAME_EFFECTS, WITH_FILTER = 255, 6, 0x0008


class Clip:
    """One WAV, ready to play. Raises ValueError when it is not plain PCM."""

    def __init__(self, data: bytes) -> None:
        try:
            with wave.open(io.BytesIO(data), "rb") as src:
                self.channels, self.bits, self.rate = src.getnchannels(), src.getsampwidth() * 8, src.getframerate()
                self.data = src.readframes(src.getnframes())
        except (wave.Error, EOFError) as exc:
            raise ValueError(f"not a plain WAV ({exc})") from exc
        self.frame = self.channels * self.bits // 8
        self.data = self.data[: len(self.data) // self.frame * self.frame]
        if not self.data:
            raise ValueError("empty")
        self.seconds = len(self.data) / self.frame / self.rate
        samples = array.array("h", self.data) if self.bits == 16 else None
        self.peak = max(max(samples), -min(samples), 1) / 32768 if samples else 1.0

    def wav(self, volume: float) -> bytes:
        """The clip as a WAV file at that volume, for the simple way of playing."""
        data = self.data
        if self.bits == 16:
            samples = array.array("h", data)
            for i, value in enumerate(samples):
                samples[i] = int(value * volume)
            data = samples.tobytes()
        out = io.BytesIO()
        with wave.open(out, "wb") as dst:
            dst.setnchannels(self.channels)
            dst.setsampwidth(self.bits // 8)
            dst.setframerate(self.rate)
            dst.writeframes(data)
        return out.getvalue()


# The structures of xaudio2.h, which packs them tightly.
class Format(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("tag", c_uint16), ("channels", c_uint16), ("rate", c_uint32), ("bytes_per_second", c_uint32),
                ("frame", c_uint16), ("bits", c_uint16), ("extra", c_uint16)]


class Buffer(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("flags", c_uint32), ("bytes", c_uint32), ("data", c_void_p), ("play_begin", c_uint32),
                ("play_length", c_uint32), ("loop_begin", c_uint32), ("loop_length", c_uint32),
                ("loop_count", c_uint32), ("context", c_void_p)]


class Filter(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("kind", c_uint32), ("frequency", c_float), ("one_over_q", c_float)]


class State(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("context", c_void_p), ("queued", c_uint32), ("played", c_uint64)]


def method(index: int, result, *args):
    """A call to the method at that place in an XAudio2 object."""
    kind = ctypes.WINFUNCTYPE(result, c_void_p, *args) if hasattr(ctypes, "WINFUNCTYPE") else None

    def call(this, *values):
        table = ctypes.cast(this, POINTER(POINTER(c_void_p))).contents
        return kind(table[index])(this, *values)

    return call


release = method(2, c_uint32)
create_source = method(5, c_int32, POINTER(c_void_p), c_void_p, c_uint32, c_float, c_void_p, c_void_p, c_void_p)
create_master = method(7, c_int32, POINTER(c_void_p), c_uint32, c_uint32, c_uint32, c_wchar_p, c_void_p, c_uint32)
set_filter = method(8, c_int32, c_void_p, c_uint32)
set_volume = method(12, c_int32, c_float, c_uint32)
destroy = method(18, None)
start = method(19, c_int32, c_uint32, c_uint32)
stop = method(20, c_int32, c_uint32, c_uint32)
submit = method(21, c_int32, c_void_p, c_void_p)
get_state = method(25, None, POINTER(State), c_uint32)
set_pitch = method(26, c_int32, c_float, c_uint32)


def must(result: int, what: str) -> None:
    if result < 0:
        raise OSError(f"{what} failed (0x{result & 0xFFFFFFFF:08X})")


class Voice:
    """One sound being played. Every call is safe after it has ended."""

    def __init__(self, handle, clip: Clip, loop: bool, level: float) -> None:
        self.handle, self.clip, self.loop, self.level = handle, clip, loop, level
        self.fade: tuple[float, float, float, float] | None = None  # from, to, began, seconds
        self.ending, self.gone_at = False, 0.0
        self.seen, self.played = time.monotonic(), 0
        self.data: list[bytes] = []  # the engine reads it while playing

    @property
    def playing(self) -> bool:
        return self.handle is not None and not self.ending

    def volume(self, level: float, over: float = 0.0) -> None:
        if not self.playing:
            return
        level = max(0.0, level)
        if over > 0:
            self.fade = (self.level, level, time.monotonic(), over)
        else:
            self.fade, self.level = None, level
            set_volume(self.handle, level, 0)

    def pitch(self, ratio: float) -> None:
        if self.playing:
            set_pitch(self.handle, min(4.0, max(0.05, ratio)), 0)

    def stop(self, fade: float = 0.01) -> None:
        if self.playing:
            self.volume(0.0, over=max(fade, 0.001))
            self.ending = True


class Silent:
    """What `play` gives back when the sound can't be steered: nothing to fade, bend or stop."""

    playing = False

    def volume(self, level: float, over: float = 0.0) -> None: ...

    def pitch(self, ratio: float) -> None: ...

    def stop(self, fade: float = 0.0) -> None: ...


class Mixer:
    def __init__(self, log=print) -> None:
        self.log, self.engine, self.master = log, None, None
        self.voices: list[Voice] = []
        self.simple, self.retry_at, self.quiet = False, 0.0, False
        try:
            ctypes.WinDLL("ole32").CoInitializeEx(None, 0)
            self.library = ctypes.WinDLL("xaudio2_9")
        except (AttributeError, OSError) as exc:
            self.simple = True
            log(f"simple sound, one at a time: {exc}")
        self.open()

    def open(self) -> bool:
        if self.engine or self.simple:
            return bool(self.engine)
        if time.monotonic() < self.retry_at:
            return False
        engine, master = c_void_p(), c_void_p()
        try:
            must(self.library.XAudio2Create(byref(engine), 0, 1), "XAudio2Create")
            must(create_master(engine, byref(master), 0, 0, 0, None, None, GAME_EFFECTS), "opening the sound device")
        except OSError as exc:
            if engine:
                release(engine)
            self.retry_at = time.monotonic() + RETRY
            if not self.quiet:
                self.log(f"no sound for now: {exc}")
                self.quiet = True
            return False
        self.engine, self.master, self.quiet = engine, master, False
        return True

    def close(self) -> None:
        for voice in list(self.voices):
            self.drop(voice)
        if self.engine:
            destroy(self.master)
            release(self.engine)
        self.engine = self.master = None

    def play(
        self, clip: Clip, volume: float = 1.0, loop: bool = False, fade_in: float = 0.0, pitch: float = 1.0, skip: float = 0.0,
        lowpass: float = 0.0,
    ):
        """Starts a sound, `skip` seconds into it. `lowpass` in Hz muffles it, as through a trunk."""
        data = clip.data[int(skip * clip.rate) * clip.frame :] if skip > 0 else clip.data
        if not data:
            return Silent()
        if self.simple:
            return self.play_simple(clip, volume, loop)
        if not self.open():
            return Silent()
        if len(self.voices) >= AT_ONCE:
            self.drop(next((v for v in self.voices if not v.loop), self.voices[0]))
        shape = Format(1, clip.channels, clip.rate, clip.rate * clip.frame, clip.frame, clip.bits, 0)
        handle = c_void_p()
        try:
            must(create_source(self.engine, byref(handle), ctypes.addressof(shape), WITH_FILTER if lowpass > 0 else 0, 4.0, None, None, None), "a new sound")
            voice = Voice(handle, clip, loop, 0.0 if fade_in > 0 else max(0.0, volume))
            set_volume(handle, voice.level, 0)
            if lowpass > 0:
                cut = Filter(0, min(1.0, 2 * math.sin(math.pi * min(lowpass, clip.rate / 6) / clip.rate)), 1.414)
                must(set_filter(handle, ctypes.addressof(cut), 0), "muffling a sound")
            if pitch != 1.0:
                set_pitch(handle, min(4.0, max(0.05, pitch)), 0)
            if fade_in > 0:
                silence = (b"\x80" if clip.bits == 8 else b"\0") * (int(clip.rate * LEAD_IN) * clip.frame)
                self.submit(voice, silence, False)
            self.submit(voice, data, loop)
            must(start(handle, 0, 0), "starting a sound")
        except OSError as exc:
            self.log(f"not played: {exc}")
            if handle:
                destroy(handle)
            return Silent()
        self.voices.append(voice)
        if fade_in > 0:
            voice.volume(volume, over=fade_in)
        return voice

    def submit(self, voice: Voice, data: bytes, loop: bool) -> None:
        voice.data.append(data)
        buffer = Buffer(0, len(data), ctypes.cast(ctypes.c_char_p(data), c_void_p), 0, 0, 0, 0, FOREVER if loop else 0, None)
        must(submit(voice.handle, ctypes.addressof(buffer), None), "handing over a sound")

    def play_simple(self, clip: Clip, volume: float, loop: bool):
        if not loop and volume > 0:
            try:
                import winsound

                # From memory Windows only plays while it waits, so it gets a file.
                path = Path(tempfile.gettempdir()) / "ks_car_sounds.wav"
                winsound.PlaySound(None, 0)
                path.write_bytes(clip.wav(min(1.0, volume)))
                winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_NODEFAULT | winsound.SND_ASYNC)
            except (ImportError, OSError, RuntimeError) as exc:
                self.log(f"not played: {exc}")
        return Silent()

    def drop(self, voice: Voice) -> None:
        if voice.handle:
            destroy(voice.handle)
        voice.handle = None
        self.voices.remove(voice)

    def tick(self) -> None:
        now, state = time.monotonic(), State()
        for voice in list(self.voices):
            if voice.fade:
                first, last, began, seconds = voice.fade
                done = min(1.0, (now - began) / seconds)
                voice.level = first + (last - first) * done
                set_volume(voice.handle, voice.level, 0)
                if done >= 1:
                    voice.fade = None
                    voice.gone_at = now + 0.03  # the engine still works through the last step
            elif voice.ending and now >= voice.gone_at:
                self.drop(voice)
                continue
            get_state(voice.handle, byref(state), 0)
            if not state.queued:
                self.drop(voice)
            elif state.played != voice.played:
                voice.played, voice.seen = state.played, now
            elif now - voice.seen > STUCK:
                self.log("the sound device went away, opening it again")
                self.close()
                return

    def wait(self, longest: float = 10.0) -> None:
        """Until everything has been played; for tests."""
        until = time.monotonic() + longest
        while self.voices and time.monotonic() < until:
            self.tick()
            time.sleep(0.005)
