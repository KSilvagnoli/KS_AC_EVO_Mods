"""The "kin-kon" of Japanese cars above 65 mph (105 km/h). Only the AE86 has it unless you want it in the others too."""
from __future__ import annotations

from live import Live
from sound import Sound


class SpeedChime(Sound):
    SET = "speed_chime"
    LOUDEST = 0.27
    others = False  # from the side menu

    def reset(self) -> None:
        self.ringing, self.next = False, 0.0

    def follow(self, now: float, live: Live) -> None:
        settings = self.sounds.settings
        if not self.sounds.clips or not (settings["default_on"] or self.others):
            return
        if not self.ringing and live.kmh >= settings["on_kmh"]:
            self.ringing, self.next = True, now
        elif live.kmh <= settings["off_kmh"]:
            self.ringing = False
        if self.ringing and now >= self.next:
            self.next = now + settings["repeat_s"]
            self.play("chime")

    def try_out(self) -> None:
        self.play("chime")
