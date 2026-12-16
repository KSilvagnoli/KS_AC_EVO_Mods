"""
EifelRP — Car deliveries and night work on the courier board
=============================================================
`SpecialJobs` sits between the job engine (`contracts.py`) and the rules in `car_delivery.py`
and `night_work.py`. Two switches in the phone's Settings: "car_delivery" and "night_work".
Off takes their offers and bonuses away at once; a job that was already accepted is finished
on the terms it was accepted with.

Both kinds are ordinary courier jobs with a mark on them ("car_delivery", "unmarked",
"night"), so the original EifelRP opens the save, shows the job and can finish or cancel it.
They always come on top of the normal courier offers, never in place of one.
"""

from __future__ import annotations

import asyncio
import math
import random
from typing import TYPE_CHECKING, Any
import uuid

from backend import car_delivery, night_work
from backend.contracts import MIN_ROAD_M, MIN_STRAIGHT_M, STOP_MIN_RADIUS_M, _poi_stop, load_name
from backend.economy import MIN_DAMAGE_REPAIR_PTS, SPAWN_GRACE_SEC
from backend.telemetry import is_eifel_free_roam
from backend.ws_server import HttpRequest

if TYPE_CHECKING:
    from backend.server import EifelCompanionApp

LAST_CALL_SEC = 60.0
ROUTE_TRIES = 24


def _clock(sec: float) -> str:
    return f"{int(sec) // 60}:{int(sec) % 60:02d}"


def _zone_m(stop: dict[str, Any]) -> float:
    return max(float(stop.get("radius_m") or 0.0), STOP_MIN_RADIUS_M)


def is_special(offer: dict[str, Any]) -> bool:
    return bool(offer.get("car_delivery") or offer.get("unmarked"))


class SpecialJobs:
    def __init__(self, garage: Any, career: Any, economy: Any, cargo: Any, rng: random.Random | None = None) -> None:
        self.db = career.db
        self.garage = garage
        self.career = career  # its `config` holds both switches
        self.economy = economy
        self.cargo = cargo
        self.rng = rng or random.Random()
        self.jobs: Any = None  # the ContractEngine, set by attach()
        saved = self.db.get_meta_json("delivery_state") or {}
        self.missing: set[str] = set(saved.get("missing") or [])
        self.seen: set[str] = set(saved.get("seen") or [])
        self.night = False
        # Rolled offers per kind. None = not rolled since the switch went on.
        self.pool: dict[str, list[dict[str, Any]] | None] = {"delivery": None, "night": None}
        self._grace_until: float | None = None
        self._was_in_car = False
        self._said: set[tuple[str, str]] = set()
        self._handed_over: str | None = None  # a customer's car that is still driven after the drop-off
        self._shown: tuple[Any, ...] = ()

    def attach(self, jobs: Any) -> None:
        self.jobs = jobs
        jobs.special = self
        self._set_borrowed()

    def _save(self) -> None:
        self.db.set_meta_json("delivery_state", {"missing": sorted(self.missing), "seen": sorted(self.seen)})

    def reset_all(self) -> None:
        """New career. Which cars the player has in ACE doesn't change with it."""
        self.pool = {"delivery": None, "night": None}
        self._handed_over = None
        self._set_borrowed()

    @property
    def delivery_on(self) -> bool:
        return bool(self.career.config["car_delivery"])

    @property
    def night_on(self) -> bool:
        return bool(self.career.config["night_work"])

    @property
    def night_rate(self) -> bool:
        return self.night_on and self.night

    # --- Offers ---
    def _routes(
        self, starts: list[dict[str, Any]], ends: list[dict[str, Any]], telemetry: dict[str, Any] | None, count: int, min_m: float
    ) -> list[dict[str, Any]]:
        """Random trips with different pickups, at least `min_m` long when there are any."""
        mapped = self.jobs.router.vectors_path.is_file()
        car = (telemetry or {}).get("car") if (telemetry or {}).get("connected") else None
        if car and abs(float(car.get("x", 0.0))) < 1e-2 and abs(float(car.get("z", 0.0))) < 1e-2:
            car = None
        pairs = [
            (a, b)
            for a in starts
            for b in ends
            if a is not b and math.hypot(float(b["x"]) - float(a["x"]), float(b["z"]) - float(a["z"])) >= MIN_STRAIGHT_M
        ]
        self.rng.shuffle(pairs)
        found = []
        for a, b in pairs[:ROUTE_TRIES]:
            ax, az, bx, bz = float(a["x"]), float(a["z"]), float(b["x"]), float(b["z"])
            route = self.jobs.router.route(ax, az, bx, bz)
            if mapped and route.get("mode") != "road":
                continue
            road_m = float(route["distance_m"]) if mapped else math.hypot(bx - ax, bz - az) * 1.25
            if road_m < MIN_ROAD_M:
                continue
            approach_m = math.hypot(ax - float(car["x"]), az - float(car["z"])) if car else 0.0
            found.append({"a": a, "b": b, "route": route, "road_m": road_m, "approach_m": approach_m, "has_car": bool(car)})
        found.sort(key=lambda r: r["road_m"] < min_m)
        picked: list[dict[str, Any]] = []
        for trip in found:
            if len(picked) < count and all(p["a"] is not trip["a"] for p in picked):
                picked.append(trip)
        return picked

    @staticmethod
    def _offer(trip: dict[str, Any], terms: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": uuid.uuid4().hex[:10],
            "job_type": "courier",
            "pickup": _poi_stop(trip["a"]),
            "dropoff": _poi_stop(trip["b"]),
            "distance_m": int(round(trip["road_m"])),
            "distance_km": round(trip["road_m"] / 1000.0, 2),
            "approach_km": round(min(10.0, trip["approach_m"] / 1000.0), 2),
            "has_approach": trip["has_car"],
            **terms,
        }

    def _cars(self, count: int, taken: set[str] = frozenset()) -> list[dict[str, Any]]:
        best = max((int(c.get("tier_rank") or 1) for c in self.garage.owned), default=1)
        known = self.seen | {str(c["catalog_id"]) for c in self.garage.owned}
        if self.career.workshop is not None:
            known |= {str(c.get("catalog_id")) for c in list(self.career.workshop.cars.values())}
        return car_delivery.pick_cars(best, set(self.missing), known, count, self.rng, taken)

    def _roll(self, pois: list[dict[str, Any]], telemetry: dict[str, Any] | None, kinds: tuple[str, ...]) -> None:
        mapped = self.jobs.router.vectors_path.is_file()
        stops = [p for p in pois if self.jobs._is_eligible_poi(p, use_road_snap=mapped)]
        if "delivery" in kinds and self.delivery_on:
            garages = [p for p in stops if p.get("category") == "garage"]
            # The map also has workshops where ACE has no garage to change cars in.
            real = [p for p in garages if "ace 0.10 garage" in str(p.get("notes") or "").lower()]
            trips = self._routes(real or garages or stops, stops, telemetry, car_delivery.OFFER_COUNT, car_delivery.MIN_DELIVERY_M)
            self.pool["delivery"] = [
                self._offer(t, car_delivery.terms(car, t["road_m"], t["approach_m"], self.rng))
                for t, car in zip(trips, self._cars(len(trips)))
            ]
        if "night" in kinds and self.night_on:
            offers = []
            for trip in self._routes(stops, stops, telemetry, night_work.UNMARKED_COUNT, MIN_ROAD_M):
                terms = night_work.terms(trip["route"], trip["road_m"], trip["approach_m"], pois)
                offers.append(self._offer(trip, {"cargo": self.rng.choice(self.cargo.unmarked_titles()), **terms}))
            self.pool["night"] = offers

    def _merge(self, offers: list[dict[str, Any]]) -> list[dict[str, Any]]:
        now = {o["id"]: o for o in offers}
        extra = list(self.pool["delivery"] or []) if self.delivery_on else []
        if self.night_rate:
            extra += self.pool["night"] or []
        return [o for o in offers if not is_special(o)] + [now.get(o["id"], o) for o in extra]

    def roll(self, offers: list[dict[str, Any]], pois: list[dict[str, Any]], telemetry: dict[str, Any] | None) -> list[dict[str, Any]]:
        """A fresh board: the courier offers plus this module's own."""
        self._roll(pois, telemetry, ("delivery", "night"))
        return self._merge(offers)

    @property
    def wants_refill(self) -> bool:
        """A switch went on while the board was already up."""
        return bool(self.jobs.offers) and (
            (self.delivery_on and self.pool["delivery"] is None) or (self.night_on and self.pool["night"] is None)
        )

    def refill(self, pois: list[dict[str, Any]], telemetry: dict[str, Any] | None) -> None:
        self._roll(pois, telemetry, tuple(kind for kind, offers in self.pool.items() if offers is None))

    def skip(self, offer_id: str, missing: bool) -> None:
        """Another car for the same trip. With `missing` this model is not offered again."""
        offers = list(self.pool["delivery"] or [])
        at = next((i for i, o in enumerate(offers) if o["id"] == offer_id), None)
        if at is None:
            raise ValueError("Offer expired — refresh the board.")
        old = offers[at]
        taken = {o["car_delivery"]["catalog_id"] for o in offers}
        if missing:
            self.mark_missing(old)
        cars = self._cars(1, taken)
        if cars:
            terms = car_delivery.terms(cars[0], old["distance_m"], old["approach_km"] * 1000.0, self.rng)
            offers[at] = {**old, "id": uuid.uuid4().hex[:10], **terms}
        else:
            del offers[at]
        self.pool["delivery"] = offers
        self.jobs.offers = self._merge(self.jobs.offers)

    def mark_missing(self, job: dict[str, Any]) -> None:
        self.missing.add(job["car_delivery"]["catalog_id"])
        self._save()

    def forget_missing(self) -> None:
        self.missing = set()
        self._save()
        self.pool["delivery"] = None

    # --- What the phone sees ---
    def view(self, offer: dict[str, Any]) -> dict[str, Any]:
        if self.night_rate and offer.get("job_type") in night_work.NIGHT_JOBS:
            return {**offer, "night_pct": night_work.NIGHT_PCT}
        return offer

    def snapshot(self) -> dict[str, Any]:
        return {
            "delivery": {"on": self.delivery_on, "hidden": len(self.missing)},
            "night": {
                "now": self.night_rate,
                "pct": night_work.NIGHT_PCT,
                "until": night_work.NIGHT_TO_H,
            },
        }

    def live(self, job: dict[str, Any]) -> dict[str, Any]:
        """Added to the live job status."""
        deal = job.get("car_delivery")
        if not deal:
            return {}
        started = job.get("stage") == "to_dropoff"
        return {
            "delivery": {
                "name": deal["name"],
                "in_car": self.garage.latest_current.get("catalog_id") == deal["catalog_id"],
                "damage": int(round(float(job.get("damage_taken") or 0.0))) if started else 0,
                "bill_eur": car_delivery.damage_bill(job) if started else 0.0,
            }
        }

    # --- Called by the job engine ---
    def mark(self, offer: dict[str, Any], job_type: str, base_eur: float) -> dict[str, Any]:
        """Added to a job when it is accepted."""
        for kind, offers in self.pool.items():
            if offers:
                self.pool[kind] = [o for o in offers if o["id"] != offer["id"]]
        out: dict[str, Any] = {}
        if offer.get("car_delivery"):
            out["car_delivery"] = dict(offer["car_delivery"])
        if self.night_rate and job_type in night_work.NIGHT_JOBS:
            out["night"] = {"eur": night_work.bonus_eur(base_eur)}
        return out

    def accept_text(self, job: dict[str, Any]) -> dict[str, str]:
        """The parts of the "Job Accepted" notification that read differently."""
        deal = job.get("car_delivery")
        if not deal:
            return {}
        return {"title": "Delivery Accepted", "message": f"Change to the {deal['name']} at {job['pickup']['name']}", "icon": "🔑"}

    def picked_up(self, job: dict[str, Any]) -> dict[str, str]:
        """The job is on its way. Returns the parts of the notification that read differently."""
        if self.night_rate and not job.get("night") and job.get("job_type") in night_work.NIGHT_JOBS:
            job["night"] = {"eur": night_work.bonus_eur(float(job["base_eur"]))}
        night = night_work.job_bonus(job)
        tail = f" · Night rate +€{night:,.0f}" if night > 0.0 else ""
        goal = job["dropoff"]["name"]
        if job.get("car_delivery"):
            return {"title": "Keys Handed Over", "message": f"{job['cargo']} → {goal}{tail}", "icon": "🔑"}
        if job.get("unmarked"):
            return {"title": "Don't Ask", "message": f"{goal} within {_clock(job['target_sec'])}{tail}"}
        if not tail:
            return {}
        return {"message": f"Head to {goal}{tail}" if job.get("job_type") == "passenger" else f"{load_name(job)} → {goal}{tail}"}

    def failed(self, job: dict[str, Any], x: float, z: float) -> dict[str, Any] | None:
        """An unmarked parcel whose time is up. Reaching the drop-off zone in time is enough."""
        if not job.get("unmarked") or float(job.get("elapsed_sec") or 0.0) <= float(job["target_sec"]):
            return None
        stop = job["dropoff"]
        if math.hypot(x - float(stop["x"]), z - float(stop["z"])) <= _zone_m(stop):
            return None
        return {
            "kind": "contract_failed",
            "job_type": "courier",
            "title": "Too Late",
            "message": f"Nobody is waiting at {stop['name']} anymore. No pay, and nothing to pay.",
            "icon": "✕",
            "variant": "danger",
            "reason": "Time limit",
        }

    def settle(self, job: dict[str, Any], total_eur: float) -> tuple[float, list[str], str]:
        """(pay, tags for the receipt, end of the notification) once a job is finished."""
        tags: list[str] = []
        note = ""
        night = night_work.job_bonus(job)
        if night > 0.0:
            total_eur += night
            tags.append(f"night +€{night:.0f}")
            note += f" · Night +€{night:,.0f}"
        if job.get("car_delivery"):
            bill = car_delivery.damage_bill(job)
            if bill > 0.0:
                total_eur = max(0.0, total_eur - bill)
                tags.append(f"damage -€{bill:.0f}")
                note += f" · €{bill:,.0f} off for damage"
            self._handed_over = str(self.garage.latest_current.get("raw_model") or "") or None
        return round(total_eur, 2), tags, note

    # --- Rules while driving ---
    def _set_borrowed(self) -> None:
        job = (self.jobs.active if self.jobs is not None else None) or {}
        deal = job.get("car_delivery")
        self.garage.borrowed_id = deal["catalog_id"] if deal and job.get("stage") == "to_dropoff" else None

    def vehicle_rule(self, cur: dict[str, Any], telemetry: dict[str, Any], now: float) -> tuple[bool, str] | None:
        """(allowed, why not) for a car delivery; None leaves it to the normal owned-car rule."""
        job = self.jobs.active
        deal = (job or {}).get("car_delivery")
        if not deal:
            return None
        live = is_eifel_free_roam(telemetry) and int(telemetry.get("status_code", 0)) == 2
        right = cur.get("catalog_id") == deal["catalog_id"]
        if self._grace_until is None or not live or not right:
            self._grace_until = now + SPAWN_GRACE_SEC
        if right:
            if now < self._grace_until:
                # The car just appeared. What it arrives with is not damage from this trip.
                self.jobs._last_haul_damage = None
            return True, ""
        if job["stage"] == "to_dropoff":
            return False, f"On hold. Get back in the {deal['name']} to go on."
        car, stop = telemetry.get("car") or {}, job["pickup"]
        dist = math.hypot(float(car.get("x", 0.0)) - float(stop["x"]), float(car.get("z", 0.0)) - float(stop["z"]))
        if dist <= _zone_m(stop):
            return False, f"Change to the {deal['name']} in the game's garage. The job then starts by itself."
        return True, ""

    def note_repair(self, points: float) -> None:
        """A repair the player has just paid for. That damage won't come off the pay as well."""
        job = self.jobs.active
        if not job or not job.get("car_delivery") or job.get("stage") != "to_dropoff" or not self.garage.is_borrowed():
            return
        deal = job["car_delivery"]
        deal["repaired"] = round(min(float(job.get("damage_taken") or 0.0), float(deal.get("repaired") or 0.0) + points), 1)
        self.db.set_active_contract(job)

    def _settled_damage(self, telemetry: dict[str, Any]) -> None:
        """After the drop-off the customer has their money, so ACE's repair of that car is not billed."""
        raw = str(self.garage.latest_current.get("raw_model") or "")
        if self._handed_over is None or not raw:
            return
        if raw != self._handed_over:
            self._handed_over = None
            return
        damage = (telemetry.get("car") or {}).get("car_damage") or []
        ref = self.economy._ref_damage
        if len(damage) >= 5 and ref is not None and ref - float(damage[4]) >= MIN_DAMAGE_REPAIR_PTS:
            self.economy._ref_damage = float(damage[4])
            self.economy._clear_repair_pending()
            self._handed_over = None

    def _news(self) -> list[dict[str, Any]]:
        """Notifications about the running job."""
        job = self.jobs.active
        if not job or job.get("stage") != "to_dropoff":
            self._was_in_car = False
            return []
        events: list[dict[str, Any]] = []

        def say(title: str, message: str, icon: str, *, once: bool = True) -> None:
            if once and (job["id"], title) in self._said:
                return
            self._said.add((job["id"], title))
            events.append({"title": title, "message": message, "icon": icon, "variant": "warn"})

        if job.get("unmarked"):
            limit = float(job["target_sec"])
            if 0.0 < limit - float(job.get("elapsed_sec") or 0.0) <= LAST_CALL_SEC < limit:
                say("One Minute Left", f"{job['dropoff']['name']} won't wait any longer than that.", "⏱")
        deal = job.get("car_delivery")
        if deal:
            if self.garage.is_borrowed():
                self._was_in_car = True
            elif self._was_in_car and self.garage.latest_current.get("raw_model"):
                self._was_in_car = False
                say("Delivery On Hold", f"Get back in the {deal['name']} to go on.", "🔑", once=False)
            bill = car_delivery.damage_bill(job)
            if bill > 0.0:
                say("That Costs You", f"€{bill:,.0f} off the pay so far for damage to the {deal['name']}.", "⚠")
        return events

    def update(self, telemetry: dict[str, Any]) -> tuple[list[dict[str, Any]], bool]:
        """Once per frame: (notifications, whether the phone should redraw its job screens)."""
        self.night = night_work.is_night(telemetry)
        self._set_borrowed()
        car_id = str(self.garage.latest_current.get("catalog_id") or "")
        if car_id and (car_id not in self.seen or car_id in self.missing):
            self.seen.add(car_id)
            self.missing.discard(car_id)
            self._save()
        self._settled_damage(telemetry)
        if not self.delivery_on:
            self.pool["delivery"] = None
        if not self.night_on:
            self.pool["night"] = None
        shown = (self.delivery_on, self.night_rate, len(self.missing))
        changed = shown != self._shown
        self._shown = shown
        board = self.jobs.offers
        if board:
            merged = self._merge(board)
            if [o["id"] for o in merged] != [o["id"] for o in board]:
                self.jobs.offers = merged
                changed = True
        return self._news(), changed


class SpecialJobsApi:
    """Endpoints and the live hook, mixed into the app through `CareerApi`."""

    special: SpecialJobs
    _special_refilling = False

    def _special_routes(self: EifelCompanionApp) -> None:
        self.server.add_route("POST", "/api/deliveries/skip", self._api_delivery_skip)
        self.server.add_route("POST", "/api/deliveries/restore", self._api_delivery_restore)

    async def _special_tick(self: EifelCompanionApp, frame: dict[str, Any]) -> None:
        events, changed = self.special.update(frame)
        for event in events:
            await self.server.broadcast_json({"type": "phone_notif", "duration_ms": 4200, **event})
            if callable(self.on_phone_peek):
                self.on_phone_peek(event["title"], event["message"], event["icon"], False, event["variant"])
            print(f"[Jobs] {event['title']} — {event['message']}", flush=True)
        if changed:
            await self._cargo_broadcast()
        if self.special.wants_refill and not self._special_refilling and not self._refreshing_offers:
            self._special_refilling = True
            asyncio.create_task(self._special_refill())

    async def _special_refill(self: EifelCompanionApp) -> None:
        try:
            await asyncio.to_thread(self.special.refill, list(self._cached_pois), dict(self.latest_telemetry))
        except Exception as exc:
            print(f"[Jobs] Extra offers failed: {exc}", flush=True)
            self.special.pool = {kind: offers or [] for kind, offers in self.special.pool.items()}
        finally:
            self._special_refilling = False

    async def _api_delivery_skip(self: EifelCompanionApp, req: HttpRequest, params: dict[str, str]) -> tuple[int, Any]:
        body = req.json()
        offer_id, missing = str(body.get("offer_id") or ""), bool(body.get("missing"))
        job = self.contracts.active
        if job and job["id"] == offer_id:
            if not job.get("car_delivery") or job["stage"] != "to_pickup":
                raise ValueError("This job has already started.")
            if missing:
                self.special.mark_missing(job)
            return await self._api_cancel_contract(req, params)
        self.special.skip(offer_id, missing)
        await self._cargo_broadcast()
        return 200, {"contracts": self.contracts.get_snapshot()}

    async def _api_delivery_restore(self: EifelCompanionApp, _req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        self.special.forget_missing()
        await self._cargo_broadcast()
        return 200, {"contracts": self.contracts.get_snapshot()}
