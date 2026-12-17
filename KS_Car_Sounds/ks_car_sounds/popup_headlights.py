"""
The motors of pop-up headlights, going up and coming down.

It follows the position the game publishes for dashboards, so it doesn't matter what moved them: the
light switch, a flash of the high beams, the key for it, or KS Pop-up Headlights.
"""
from __future__ import annotations

from soundset import SoundSet

OFF_RAISED = 1514  # in the graphics page: 1 while the headlights are up or on their way up
LOUDEST = 0.45  # the sound at 100 %; at 60 % it's what the set suggests
CUT_FADE = 0.03  # seconds; turning them around halfway fades one sound into the other
SETTLED = 1.0  # seconds in a car before a change counts, so getting in plays nothing


class PopupHeadlights:
    def __init__(self, mixer, log=print) -> None:
        self.mixer, self.log, self.sounds = mixer, log, SoundSet("popup_headlights", log)
        self.volume = 0.0
        self.raised: bool | None = None
        self.since: float | None = None
        self.moved_at, self.voice = float("-inf"), None
        self.came_from = 0.0  # how far up they were when they last turned around, 0 to 1

    def load(self, car: str | None) -> None:
        self.sounds.load(car)
        self.raised, self.since, self.moved_at, self.came_from = None, None, float("-inf"), 0.0

    def travel(self, up: bool) -> float:
        return self.sounds.settings["up_ms" if up else "down_ms"] / 1000

    def height(self, now: float) -> float:
        """How far up they are by now, 0 to 1."""
        way = (now - self.moved_at) / self.travel(bool(self.raised))
        return min(1.0, self.came_from + way) if self.raised else max(0.0, self.came_from - way)

    def step(self, now: float, live: bool, raised: bool) -> None:
        if not self.sounds.clips:
            return
        if self.since is None and live:
            self.since = now
        if raised == self.raised:
            return
        new_here = self.raised is None or self.since is None or now - self.since < SETTLED
        height = float(raised) if new_here else self.height(now)
        self.raised, self.came_from, self.moved_at = raised, height, now
        if new_here or not live:
            return
        self.play(raised, height)
        self.log(f"headlights {'up' if raised else 'down'}" + (f", from {height:.0%}" if 0 < height < 1 else ""))

    def play(self, up: bool, height: float) -> None:
        if self.voice:
            self.voice.stop(CUT_FADE)
        self.voice = None
        clip = self.sounds.pick("up" if up else "down")
        if clip and self.volume > 0:
            skip = (height if up else 1 - height) * self.travel(up)  # halfway up, half of the way is done
            self.voice = self.mixer.play(clip, self.volume * LOUDEST, skip=skip, fade_in=CUT_FADE if skip > 0 else 0)

    def sample(self) -> None:
        """What the volume slider plays when it's moved: the car's own, or the Miata's."""
        if not self.sounds.clips:
            mine, self.sounds = self.sounds, SoundSet(self.sounds.name, self.log)
            if self.sounds.load("mazda_mx5_na"):
                self.play(True, 0.0)
            self.sounds = mine
        else:
            self.play(True, 0.0)
