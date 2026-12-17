"""The clicks of the light switch, the wiper stalk, the high beam stalk and the hazard button."""
from __future__ import annotations

from live import Live
from sound import Sound

POWER = 0.25  # seconds around the ignition changing in which the lights change by themselves
BLINK = 0.9  # seconds; hazards that come back sooner are blinking, nobody pressed the button
FLASH_GAP = 0.3


class Switches(Sound):
    SET = "light_wiper_clicks"
    LOUDEST = 0.6
    LEVELS = {"flash": 0.8}

    def reset(self) -> None:
        self.lights = self.wipers = 0
        self.flash = self.hazard = self.ignition = self.blinks = False
        self.power_at = self.flash_at = self.hazard_at = float("-inf")

    def sync(self, live: Live) -> None:
        self.lights, self.wipers, self.flash, self.hazard, self.ignition = live.lights, live.wipers, live.flash, live.hazard, live.ignition

    def follow(self, now: float, live: Live) -> None:
        if live.ignition != self.ignition:
            self.ignition, self.power_at = live.ignition, now
        if live.lights != self.lights:
            if now - self.power_at > POWER:
                self.play("light_on" if live.lights > self.lights else "light_off")
            self.lights = live.lights
        if live.wipers != self.wipers:
            if now - self.power_at > POWER:
                self.play("wiper_up" if live.wipers > self.wipers else "wiper_down")
            self.wipers = live.wipers
        if live.flash != self.flash:
            self.flash = live.flash
            if live.flash and now - self.flash_at > FLASH_GAP:
                self.flash_at = now
                self.play("flash")
        self.hazards(now, live.hazard)

    def hazards(self, now: float, on: bool) -> None:
        if on and not self.hazard:
            if now - self.hazard_at > BLINK:
                self.play("hazard")
            else:
                self.blinks = True  # the game shows the lamps, not the button
            self.hazard = True
        elif not on and self.hazard and (not self.blinks or now - self.hazard_at > BLINK):
            self.hazard = False
            self.play("hazard")
            self.hazard_at = now
        if on:
            self.hazard_at = now

    def try_out(self) -> None:
        self.play("light_on" if "light_on" in self.sounds.clips else "flash")
