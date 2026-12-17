"""
EifelRP — Street time trials
============================
Fixed routes between places on the map, on the same roads the courier jobs use. Switch
"time_trials" in Settings.

A run: stop at the start place, drive off, and the clock starts at a line on the road behind it. From
there every checkpoint (one each 100 m) has to be crossed in order up to the finish line, so a shortcut
never counts. Away from the route, a teleport, a reset or repaired car, another car, or a job that
you take ends the run. A pause stops the clock.

Medal times come from the route itself: a point-mass car per class brakes, corners and accelerates
along the road map, slows down for the speed cameras and loses some time to a real driver. Only
driving can tell whether they feel right. `tools/time_trials.py` prints them all.

A medal pays once per route and class, a better one the difference. Best times are kept per route and
car in the `meta` table, which the original EifelRP ignores.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
import math
from typing import TYPE_CHECKING, Any, Callable

from backend.car_catalog import CAR_TIERS
from backend.contracts import STOP_DWELL_SEC, STOP_MIN_RADIUS_M, _extract_damage, _round10, compute_contract_payout
from backend.job_extras import bends_per_km
from backend.nordschleife import LAP_MAX_RESET_DROP, _seg_point_dist, format_lap_time
from backend.rivals import Rivals
from backend.seed_pois import build_starter_pois
from backend.shared_route import clean_waypoint
from backend.telemetry import is_eifel_free_roam
from backend.ws_server import HttpRequest

if TYPE_CHECKING:
    from backend.server import EifelCompanionApp

META_KEY = "time_trials"
REPLY_AFTER_SEC = 6.0  # a beaten rival's text would cover the result otherwise

# id, name, start place, finish place. The ids are in the save: never change one.
ROUTES = (
    ("nurburg_barweiler", "Nürburg to Barweiler", "Mamma Mia Paddock", "Aral Tankstelle Barweiler"),
    ("barweiler_nurburg", "Barweiler to Nürburg", "Aral Tankstelle Barweiler", "Mamma Mia Paddock"),
    ("nurburg_adenau", "Nürburg to Adenau", "Mamma Mia Paddock", "Aral Tankstelle Adenau"),
    ("adenau_nurburg", "Adenau to Nürburg", "Aral Tankstelle Adenau", "Mamma Mia Paddock"),
    ("barweiler_adenau", "Barweiler to Adenau", "Aral Tankstelle Barweiler", "Aral Tankstelle Adenau"),
    ("adenau_barweiler", "Adenau to Barweiler", "Aral Tankstelle Adenau", "Aral Tankstelle Barweiler"),
    ("meuspath_breidscheid", "Meuspath to Breidscheid", "Porsche Service Zentrum", "24h Tankstelle Hoffmann"),
    ("breidscheid_meuspath", "Breidscheid to Meuspath", "24h Tankstelle Hoffmann", "Porsche Service Zentrum"),
    ("kartbahn_meuspath", "Kart Track to Meuspath", "ring°kartbahn", "Porsche Service Zentrum"),
    ("meuspath_kartbahn", "Meuspath to Kart Track", "Porsche Service Zentrum", "ring°kartbahn"),
    ("barweiler_meuspath", "Barweiler to Meuspath", "Aral Tankstelle Barweiler", "Porsche Service Zentrum"),
    ("meuspath_barweiler", "Meuspath to Barweiler", "Porsche Service Zentrum", "Aral Tankstelle Barweiler"),
)

LINE_M = 120.0  # the start line is this far into the route and the finish line this far before its end
GATE_STEP_M = 100.0
GATE_HALF_WIDTH_M = 30.0  # the road map is within 10 m of the roads Kevin drove
OFF_ROUTE_M = 120.0
JUMP_M = 20.0  # on top of what the speed explains

# Reference car per class: power in W per kg with driver (a third of the class has less), grip in g, top speed in km/h.
REFERENCE = {
    "starter": (95.0, 0.95, 190.0),
    "street": (130.0, 1.0, 240.0),
    "sport": (205.0, 1.1, 280.0),
    "super": (245.0, 1.25, 290.0),
    "gt": (340.0, 1.45, 290.0),
}
# Medal time over the time of the reference car, and the share of what a courier job over the route pays.
MEDALS = {"gold": (1.15, 0.30), "silver": (1.28, 0.20), "bronze": (1.45, 0.10)}
BETTER = ("", "bronze", "silver", "gold")

STEP_M = 10.0
SMOOTH = 2  # points to each side: takes the corners off the road map's straight pieces
G = 9.81


def sample(points: list[Any], step: float = STEP_M) -> list[tuple[float, float]]:
    """The route as points `step` meters apart."""
    out, due = [(float(points[0][0]), float(points[0][1]))], step
    for (ax, az), (bx, bz) in zip(points, points[1:]):
        length = math.hypot(bx - ax, bz - az)
        while due <= length:
            out.append((ax + (bx - ax) * due / length, az + (bz - az) * due / length))
            due += step
        due -= length
    return out


def _smooth(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out = []
    for i in range(len(pts)):
        n = min(SMOOTH, i, len(pts) - 1 - i)
        near = pts[i - n : i + n + 1]
        out.append((sum(x for x, _ in near) / len(near), sum(z for _, z in near) / len(near)))
    return out


def _bend(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
    """1 / radius of the circle through three points."""
    cross = abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
    sides = math.dist(a, b) * math.dist(b, c) * math.dist(a, c)
    return 2.0 * cross / sides if sides else 0.0


def drive_time(points: list[Any], car: tuple[float, float, float], cameras: list[dict[str, Any]] = ()) -> float:
    """Seconds from the start line to the finish line after a start from standing, without a mistake."""
    power, grip, top = car[0] * 0.85, car[1] * G, car[2] / 3.6
    pts = _smooth(sample(points))
    speed = []
    for i, (x, z) in enumerate(pts):
        bend = _bend(pts[i - 2], (x, z), pts[i + 2]) if 2 <= i < len(pts) - 2 else 0.0
        v = min(top, math.sqrt(grip / bend)) if bend > 1e-6 else top
        for cam in cameras:
            if math.hypot(x - cam["x"], z - cam["z"]) <= float(cam.get("radius_m") or 30.0):
                v = min(v, float(cam["speed_limit_kmh"]) / 3.6)
        speed.append(v)
    speed[0] = 1.0
    gaps = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
    for i, gap in enumerate(gaps):
        v = speed[i]
        push = min(grip * 0.5, power / v) - power * v * v / top**3  # air drag eats all of the power at top speed
        speed[i + 1] = min(speed[i + 1], math.sqrt(max(1.0, v * v + 2.0 * push * gap)))
    for i in range(len(gaps) - 1, -1, -1):
        speed[i] = min(speed[i], math.sqrt(speed[i + 1] ** 2 + 2.0 * grip * gaps[i]))
    skip = int(LINE_M / STEP_M)
    return sum(2.0 * gap / (a + b) for gap, a, b in list(zip(gaps, speed, speed[1:]))[skip:-skip])


def medal_times(ideal: dict[str, float]) -> dict[str, dict[str, int]]:
    """Whole seconds per class and medal, from the time of each class's reference car."""
    return {tier: {m: math.ceil(sec * factor) for m, (factor, _) in MEDALS.items()} for tier, sec in ideal.items()}


def medal_pay(road_m: float, tier: str) -> dict[str, int]:
    base = compute_contract_payout(road_m)["base_eur"] * CAR_TIERS[tier]["payout_mult"]
    return {m: int(_round10(base * share)) for m, (_, share) in MEDALS.items()}


def medal_for(sec: float, times: dict[str, int]) -> str:
    return next((m for m in MEDALS if sec <= times[m]), "")


def make_gates(points: list[Any]) -> list[tuple[float, float, float, float]]:
    """Lines across the road as (x, z, direction x, direction z), from the start line to the finish line."""
    pts = sample(points)
    line, step = int(LINE_M / STEP_M), int(GATE_STEP_M / STEP_M)
    last = len(pts) - 1 - line
    gates = []
    for i in [*range(line, last - step // 2, step), last]:
        (ax, az), (bx, bz) = pts[i - 1], pts[i + 1]
        length = math.hypot(bx - ax, bz - az)
        gates.append((*pts[i], (bx - ax) / length, (bz - az) / length))
    return gates


def crossed(a: tuple[float, float], b: tuple[float, float], gate: tuple[float, float, float, float]) -> float | None:
    """How far along the step a-b (0 to 1) the car crossed the line in the route's direction, or None."""
    x, z, dx, dz = gate
    before = (a[0] - x) * dx + (a[1] - z) * dz
    after = (b[0] - x) * dx + (b[1] - z) * dz
    if not before < 0.0 <= after:
        return None
    part = before / (before - after)
    off = math.hypot(a[0] + (b[0] - a[0]) * part - x, a[1] + (b[1] - a[1]) * part - z)
    return part if off <= GATE_HALF_WIDTH_M else None


def _clock(sec: int) -> str:
    return f"{sec // 60}:{sec % 60:02d}"


def _near(place: dict[str, Any], x: float, z: float) -> bool:
    return math.hypot(place["x"] - x, place["z"] - z) < 1.0


class TimeTrials:
    def __init__(self, db: Any, garage: Any, config: dict[str, Any], router: Any) -> None:
        self.db = db
        self.garage = garage
        self.config = config  # the career's switches
        self.router = router
        self.routes: dict[str, dict[str, Any]] = {}
        self.run: dict[str, Any] | None = None
        self.rival: Callable[[str, str], dict[str, Any] | None] = lambda _route, _tier: None  # set by the app
        self.last: dict[str, Any] | None = None  # the newest finished run, for the result card
        self._made_for: Any = None
        self._runs = 0
        saved = db.get_meta_json(META_KEY) or {}
        self.best: dict[str, dict[str, dict[str, Any]]] = saved.get("best") or {}  # route -> car -> record
        self.medals: dict[str, dict[str, dict[str, Any]]] = saved.get("medals") or {}  # route -> class -> medal, paid

    def reset_all(self) -> None:
        self.best, self.medals, self.run, self.last = {}, {}, None, None
        self.db.set_meta_json(META_KEY, {})

    # --- Routes ---
    def _cameras(self, pois: list[dict[str, Any]]) -> tuple[tuple[Any, ...], ...]:
        return tuple((p["x"], p["z"], p.get("radius_m"), p["speed_limit_kmh"]) for p in pois if p["category"] == "blitzer" and p.get("speed_limit_kmh"))

    def wants_routes(self, pois: list[dict[str, Any]]) -> bool:
        """The road map or a camera changed. Not during a run: its medal times stay."""
        return self.config["time_trials"] and self.run is None and self._map_key(pois) != self._made_for

    def _map_key(self, pois: list[dict[str, Any]]) -> Any:
        path = self.router.vectors_path
        return (path.stat().st_mtime if path.is_file() else None, self._cameras(pois))

    def make_routes(self, pois: list[dict[str, Any]]) -> None:
        """Takes about half a second, so the server does it in a thread."""
        key = self._map_key(pois)
        cameras = [{"x": x, "z": z, "radius_m": r, "speed_limit_kmh": kmh} for x, z, r, kmh in key[1]]
        places = {p["name"]: p for p in build_starter_pois()}  # fixed: your own pins must not move a route
        routes = {}
        for rid, name, start, finish in ROUTES:
            a, b = places[start], places[finish]
            road = self.router.route(a["x"], a["z"], b["x"], b["z"])
            if road["mode"] != "road":
                continue
            points = road["points"]
            ideal = {tier: drive_time(points, car, cameras) for tier, car in REFERENCE.items()}
            routes[rid] = {
                "id": rid,
                "name": name,
                "from": a,
                "to": b,
                "points": points,
                "maneuvers": road["maneuvers"],
                "gates": make_gates(points),
                "road_m": float(road["distance_m"]),
                "bends": bends_per_km(points),
                "ideal": ideal,
                "times": medal_times(ideal),
            }
        self.routes, self._made_for = routes, key

    # --- The run ---
    def start(self, route_id: str) -> None:
        if not self.config["time_trials"]:
            raise ValueError("Time trials are switched off in Settings.")
        if route_id not in self.routes:
            raise ValueError("This route isn't ready yet. Wait for the road map to load.")
        self._runs += 1
        self.run = {
            "key": f"trial:{self._runs}", "route": route_id, "stage": "to_start", "sec": 0.0, "gate": 0,
            "dwell": 0.0, "car": None, "pos": None, "dmg": None, "ts": None, "kmh": 0.0,
        }

    def stop(self) -> bool:
        had, self.run = self.run is not None, None
        return had

    def _end(self, why: str) -> dict[str, Any]:
        name = self.routes[self.run["route"]]["name"]
        timed = self.run["stage"] == "running"
        self.run = None
        return {"title": "Time Trial Over" if timed else "Time Trial Off", "message": f"{name}: {why}", "icon": "⏱", "variant": "warn"}

    def update(self, frame: dict[str, Any], now: float, busy: bool) -> dict[str, Any] | None:
        """Once per telemetry frame. Returns an event to announce; one with "paid" also changed the bank."""
        run = self.run
        if run is None:
            return None
        if not self.config["time_trials"]:
            return self._end("switched off in Settings.")
        if busy:
            return self._end("you took a job.")
        if not is_eifel_free_roam(frame):
            run["pos"] = run["ts"] = None
            return self._end("you left free roam.") if run["stage"] != "to_start" else None

        car, route = frame["car"], self.routes[run["route"]]
        pos, kmh = (float(car["x"]), float(car["z"])), float(car.get("speed_kmh") or 0.0)
        old, gone, top_kmh = run["pos"] or pos, now - (now if run["ts"] is None else run["ts"]), max(kmh, run["kmh"])
        moved = math.dist(old, pos)
        # A pause online doesn't stop the car, so then the clock goes on too.
        dt = min(0.5, gone) if int(frame["status_code"]) == 2 or moved > 0.3 else 0.0
        run["pos"], run["ts"], run["kmh"] = pos, now, kmh

        if run["stage"] != "to_start":
            if run["car"] != str((frame.get("driver") or {}).get("car_model") or "").strip():
                return self._end("you changed cars.")
            if frame.get("physics_valid", True) is not False:
                damage = _extract_damage(car)
                if run["dmg"] is not None and damage <= run["dmg"] - LAP_MAX_RESET_DROP:
                    return self._end("the car was reset or repaired.")
                run["dmg"] = damage
            if moved > JUMP_M + 3.0 * top_kmh / 3.6 * max(gone, 0.1):
                return self._end("the car was moved.")

        if run["stage"] == "running":
            return self._timed(run, route, old, pos, dt, frame)
        return self._waiting(run, route, old, pos, kmh, dt, frame)

    def _waiting(self, run, route, old, pos, kmh, dt, frame) -> dict[str, Any] | None:
        """Driving to the start place, stopping there, and from there up to the start line."""
        away = math.hypot(pos[0] - route["from"]["x"], pos[1] - route["from"]["z"])
        if run["stage"] == "ready":
            part = crossed(old, pos, route["gates"][0])
            if part is not None:
                run.update(stage="running", gate=1, sec=(1.0 - part) * dt)
                goal = self._goal(run["route"], self._tier())
                return {"title": "Go!", "message": f"The clock is running. {goal}", "icon": "⏱", "variant": "default"}
            if away > OFF_ROUTE_M + LINE_M:
                run.update(stage="to_start", dwell=0.0)
            return None
        current = self.garage.latest_current
        stopped = away <= max(STOP_MIN_RADIUS_M, route["from"]["radius_m"]) and kmh < 3.0 and current["allowed_for_jobs"]
        run["dwell"] = run["dwell"] + dt if stopped else 0.0
        if run["dwell"] < STOP_DWELL_SEC:
            return None
        run.update(stage="ready", car=current["raw_model"], dmg=None)
        return {"title": "Ready", "message": "Drive off. The clock starts at the line.", "icon": "⏱", "variant": "default"}

    def _timed(self, run, route, old, pos, dt, frame) -> dict[str, Any] | None:
        gates, part = route["gates"], None
        while run["gate"] < len(gates):
            hit = crossed(old, pos, gates[run["gate"]])
            if hit is None:
                break
            part = hit
            run["gate"] += 1
        if run["gate"] == len(gates):
            run["sec"] += part * dt
            return self._finish(run, route, frame)
        run["sec"] += dt
        (ax, az, *_), (bx, bz, *_) = gates[run["gate"] - 1 : run["gate"] + 1]
        if _seg_point_dist(ax, az, bx, bz, *pos) > OFF_ROUTE_M:
            return self._end(f"you left the route at checkpoint {run['gate']} of {len(gates) - 1}.")
        return None

    def _tier(self) -> str:
        return self.garage.latest_current.get("tier") or "starter"

    def _goal(self, route_id: str, tier: str) -> str:
        """The next medal to drive for."""
        have = self.medals.get(route_id, {}).get(tier, {}).get("medal", "")
        medal = BETTER[min(BETTER.index(have) + 1, 3)]
        return f"{medal.capitalize()}: {_clock(self.routes[route_id]['times'][tier][medal])}"

    def _finish(self, run: dict[str, Any], route: dict[str, Any], frame: dict[str, Any]) -> dict[str, Any]:
        current, tier, rid = self.garage.latest_current, self._tier(), route["id"]
        sec = round(run["sec"], 2)
        medal = medal_for(sec, route["times"][tier])
        clock = str((frame.get("clock") or {}).get("formatted") or "")
        car_id, car = str(current.get("catalog_id") or run["car"]), str(current.get("owned_car_name") or run["car"])

        record = self.best.setdefault(rid, {}).get(car_id)
        new_best = record is None or sec < record["sec"]
        if new_best:
            self.best[rid][car_id] = {
                "sec": sec, "car": car, "tier": tier, "medal": medal, "clock": clock,
                "at": datetime.now().astimezone().isoformat(timespec="seconds"),
            }
        have = self.medals.setdefault(rid, {}).get(tier) or {"medal": "", "paid": 0}
        paid = 0
        if BETTER.index(medal) > BETTER.index(have["medal"]):
            paid = max(0, medal_pay(route["road_m"], tier)[medal] - have["paid"])
            self.medals[rid][tier] = {"medal": medal, "paid": have["paid"] + paid}
        self.db.set_meta_json(META_KEY, {"best": self.best, "medals": self.medals})
        if paid:
            self.db.record_transaction(
                kind="income", amount=paid, title=f"Trial · {route['name']}", detail=f"{medal.capitalize()} medal in {format_lap_time(sec)}",
                car_model=run["car"], game_clock=clock,
            )
        self.last = {
            "route": rid, "name": route["name"], "car_id": car_id, "car": car, "tier": tier, "sec": sec, "medal": medal, "paid": paid,
            "new_best": new_best, "before": record["sec"] if record else None,
        }
        self.run = None
        bits = [f"{route['name']} in {format_lap_time(sec)}."]
        if paid:
            bits.append(f"+€{paid:,}.")
        if new_best and record:
            bits.append(f"{record['sec'] - sec:.1f} s faster than before.")
        if not medal:
            bits.append(f"Bronze needs {_clock(route['times'][tier]['bronze'])}.")
        return {"title": f"{medal.capitalize()} Medal" if medal else "Finished", "message": " ".join(bits), "icon": "🏅" if medal else "⏱", "variant": "default", "paid": paid}

    # --- What the pages show ---
    def nav(self, sx: float, sz: float, tx: float, tz: float) -> dict[str, Any] | None:
        """The rest of the route for the phone's map. The road router might prefer another road to the finish."""
        run = self.run
        if run is None or run["stage"] == "to_start" or not _near(self.routes[run["route"]]["to"], tx, tz):
            return None
        route = self.routes[run["route"]]
        points, gate = route["points"], route["gates"][run["gate"]]
        due, rest = LINE_M + run["gate"] * GATE_STEP_M if run["stage"] == "running" else 0.0, []
        for a, b in zip(points, points[1:]):
            due -= math.dist(a, b)
            if due < 0.0:
                rest.append(b)
        way = [[round(sx, 1), round(sz, 1)], *([[round(v, 1) for v in gate[:2]]] if run["stage"] == "running" else [points[0]]), *rest]
        return {
            "mode": "road", "distance_m": round(sum(math.dist(a, b) for a, b in zip(way, way[1:]))), "points": way,
            "maneuvers": route["maneuvers"], "initial_uturn": False,
        }

    def waypoint(self) -> dict[str, Any] | None:
        if self.run is None:
            return None
        route, timed = self.routes[self.run["route"]], self.run["stage"] != "to_start"
        stop = route["to" if timed else "from"]
        return clean_waypoint({**stop, "poiId": None, "jobKey": f"{self.run['key']}:{timed}", "jobStage": "to_dropoff" if timed else "to_pickup", "jobType": "trial"})

    def live(self) -> dict[str, Any] | None:
        """The running trial, in whole seconds so that it isn't sent 20 times a second."""
        run = self.run
        if run is None:
            return None
        tier, current = self._tier(), self.garage.latest_current
        return {
            "route": run["route"], "name": self.routes[run["route"]]["name"], "stage": run["stage"], "sec": int(run["sec"]),
            "gate": run["gate"], "gates": len(self.routes[run["route"]]["gates"]) - 1, "tier": tier,
            "goal": self._goal(run["route"], tier), "rival": self.rival(run["route"], tier), "locked": "" if current.get("allowed_for_jobs") else current.get("reason") or "",
        }

    def get_snapshot(self) -> dict[str, Any]:
        tier = self._tier()
        return {
            "on": self.config["time_trials"],
            "tier": tier,
            "tier_label": CAR_TIERS[tier]["label"],
            "live": self.live(),
            "last": self.last,
            "routes": [
                {
                    "id": rid, "name": r["name"], "from": r["from"]["name"], "to": r["to"]["name"], "km": round(r["road_m"] / 1000.0, 2),
                    "bends": round(r["bends"]), "times": r["times"][tier], "pay": medal_pay(r["road_m"], tier),
                    "medals": {t: m["medal"] for t, m in self.medals.get(rid, {}).items()},
                    "paid": self.medals.get(rid, {}).get(tier, {}).get("paid", 0),
                    "rival": self.rival(rid, tier),
                    "best": sorted(self.best.get(rid, {}).values(), key=lambda b: b["sec"]),
                }
                for rid, r in self.routes.items()
            ],
        }


class TimeTrialsApi:
    """Endpoints and the live hook, mixed into the app through `CareerApi`."""

    trials: TimeTrials
    rivals: Rivals
    _trials_making = False
    _trial_shown: Any = None
    _rival_reply: Any = None  # when to show it, and the text

    def _trials_routes(self: EifelCompanionApp) -> None:
        self.server.add_route("POST", "/api/trials/start", self._api_trial_start)
        self.server.add_route("POST", "/api/trials/stop", self._api_trial_stop)

    async def _trials_tick(self: EifelCompanionApp, frame: dict[str, Any], now: float) -> None:
        busy = bool(self.contracts.active or self.messages.active_quest)
        event = self.trials.update(frame, now, busy)
        live = self.trials.live()
        text = None
        if event and "paid" in event:
            reply = self.rivals.finished(self.trials.last, frame)
            if reply:
                self._rival_reply = (now + REPLY_AFTER_SEC, reply)
                event["paid"] += reply["paid"]
        elif self._rival_reply and now >= self._rival_reply[0]:
            text, self._rival_reply = self._rival_reply[1], None
        else:
            lap = self.lap_tracker.latest_live
            text = self.rivals.update(frame, now, bool(busy or live or lap.get("armed") or lap.get("exam_session_active")))
        if event:
            await self._career_announce(event, money=bool(event.get("paid")))
        elif live != self._trial_shown:
            await self.server.broadcast_json({"type": "trial_live", "live": live})
        self._trial_shown = live
        if text:
            await self._sync_and_broadcast_messages(extra_events=[text])
            await self._career_broadcast()
        if self.trials.wants_routes(self._cached_pois) and not self._trials_making:
            self._trials_making = True
            asyncio.create_task(self._trials_make())

    async def _trials_make(self: EifelCompanionApp) -> None:
        try:
            await asyncio.to_thread(self.trials.make_routes, list(self._cached_pois))
            await self._career_broadcast()
        finally:
            self._trials_making = False

    async def _api_trial_start(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        if self.contracts.active or self.messages.active_quest:
            raise ValueError("Finish or cancel your job first.")
        self.trials.start(str(req.json().get("route") or ""))
        return 200, {"career": await self._career_broadcast()}

    async def _api_trial_stop(self: EifelCompanionApp, _req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        self.trials.stop()
        return 200, {"career": await self._career_broadcast()}
