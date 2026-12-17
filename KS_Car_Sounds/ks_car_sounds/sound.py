"""What the sounds of a set have in common. Each one lives in its own file and follows `Live`."""
from __future__ import annotations

from board_note import BoardNote
from live import Live
from soundset import SoundSet

SPARE = "mazda_mx5_na"  # plays when a slider is moved in a car without that sound


class Sound:
    SET = ""  # the file in the folder "sets"
    LOUDEST = 1.0  # how loud it is with the slider at 100 %; at 60 % about twice what the set's maker suggests
    LEVELS: dict[str, float] = {}  # how loud its events are next to each other

    def __init__(self, mixer, note: BoardNote, log=print) -> None:
        self.mixer, self.note, self.log = mixer, note, log
        self.sounds, self.volume = SoundSet(self.SET, log), 0.0
        self.due: list[tuple[float, str, float]] = []  # when, event, level
        self.reset()

    def load(self, car: str | None) -> None:
        self.quiet()
        self.due = []
        self.sounds.load(car)
        self.reset()

    def step(self, now: float, live: Live) -> None:
        """Call this all the time while driving or sitting in the car."""
        if live.settled:
            for entry in [d for d in self.due if d[0] <= now]:
                self.due.remove(entry)
                self.play(entry[1], entry[2])
            self.follow(now, live)
        else:
            self.sync(live)

    def play(self, event: str, level: float = 1.0, **how):
        """The voice, or None when there's nothing to play."""
        clip = self.sounds.pick(event)
        gain = self.volume * self.LOUDEST * self.LEVELS.get(event, 1.0) * level
        return self.mixer.play(clip, min(gain, 0.95 / clip.peak), **how) if clip and gain > 0 else None

    def later(self, at: float, event: str, level: float = 1.0) -> None:
        self.due.append((at, event, level))

    def sample(self) -> None:
        """What the volume slider plays when it's moved."""
        if self.sounds.clips:
            self.try_out()
            return
        mine, self.sounds = self.sounds, SoundSet(self.SET, self.log)
        if self.sounds.load(SPARE) or self.sounds.load("toyota_ae86") or self.sounds.load("bmw_m2"):
            self.try_out()
        self.sounds = mine

    # --- For each sound to fill in
    def reset(self) -> None:
        """Another car."""

    def sync(self, live: Live) -> None:
        """Take in how things are, without a sound."""

    def follow(self, now: float, live: Live) -> None:
        """Play what happened since the last time."""

    def quiet(self) -> None:
        """The game is paused: whatever goes on and on falls silent."""

    def try_out(self) -> None:
        """One short example."""


class Loop:
    """A sound that goes on, with a level and pitch that follow the car. At 0 it ends."""

    def __init__(self, sound: Sound, fade: float = 0.08) -> None:
        self.sound, self.fade, self.voice, self.next = sound, fade, None, 0.0

    def set(self, now: float, event: str, level: float, pitch: float = 1.0) -> None:
        if level <= 0 or self.sound.volume <= 0:
            self.stop()
            return
        if self.voice is None or not self.voice.playing:
            self.voice = self.sound.play(event, level, loop=True, fade_in=self.fade, pitch=pitch)
            self.next = now + self.fade
        elif now >= self.next:
            self.next = now + 0.04
            self.voice.volume(self.sound.volume * self.sound.LOUDEST * self.sound.LEVELS.get(event, 1.0) * level, over=0.05)
            self.voice.pitch(pitch)

    def stop(self, fade: float | None = None) -> None:
        if self.voice:
            self.voice.stop(self.fade if fade is None else fade)
        self.voice = None
