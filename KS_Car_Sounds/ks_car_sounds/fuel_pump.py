"""Switching the ignition on: the key and its relays, and in cars that have it the fuel pump building up pressure."""
from __future__ import annotations

from live import Live
from sound import Sound

PRIME_AFTER = 0.07  # seconds after the key
OFF_FOR = 0.5  # seconds the ignition has to be off; it flickers while the starter turns
CUT = 0.1
EXPOSED = ("external", "race")  # pumps you hear more of


class FuelPump(Sound):
    SET = "fuel_pump"
    LOUDEST = 0.57
    LEVELS = {"prime": 0.6}

    def reset(self) -> None:
        self.ignition, self.off_at, self.prime_at, self.voice = False, float("-inf"), None, None

    def sync(self, live: Live) -> None:
        self.ignition, self.prime_at = live.ignition, None

    def follow(self, now: float, live: Live) -> None:
        busy = live.starter or live.engine
        if live.ignition != self.ignition:
            self.ignition = live.ignition
            if not live.ignition:
                self.off_at = now
            elif not live.engine and now - self.off_at > OFF_FOR:
                self.play("ignition_click")
                # With the game's automatic ignition the starter turns at once, and the pump drowns in it.
                self.prime_at = None if busy else now + PRIME_AFTER
        if busy or not live.ignition:
            self.prime_at = None
            self.quiet()
        elif self.prime_at is not None and now >= self.prime_at:
            self.prime_at = None
            self.voice = self.play("prime", 1.3 if self.sounds.settings.get("pump_type") in EXPOSED else 1.0)

    def quiet(self) -> None:
        if getattr(self, "voice", None):
            self.voice.stop(CUT)
        self.voice = None

    def try_out(self) -> None:
        self.play("ignition_click")
        if "prime" in self.sounds.clips:
            self.play("prime")
