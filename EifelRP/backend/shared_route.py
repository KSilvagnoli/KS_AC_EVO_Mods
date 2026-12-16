"""
EifelRP — the one GPS route that every phone and the in-game map show.

A page used to keep its route to itself. Here the server holds it: a phone sends what you picked, the
job you are on sets its next stop, and all pages follow. Leaving a job's route keeps it off until
the next stop. After a detour the job's route comes back.
"""

from __future__ import annotations

import math
from typing import Any

TAXI_GATE = {"x": 3979.2, "z": 4883.8, "name": "Touristenfahrten Gate", "category": "landmark", "poiId": None, "radius_m": 40}


def _same(a: dict[str, Any] | None, b: dict[str, Any] | None) -> bool:
    if a is None or b is None:
        return a is b
    if a["jobKey"] or b["jobKey"]:
        return a["jobKey"] == b["jobKey"]
    return (a["x"], a["z"], a["name"]) == (b["x"], b["z"], b["name"])


def _text(value: Any, size: int) -> str | None:
    return str(value)[:size] if value else None


def clean_waypoint(raw: dict[str, Any]) -> dict[str, Any]:
    x, z, radius = float(raw["x"]), float(raw["z"]), float(raw.get("radius_m") or 30)
    if not all(map(math.isfinite, (x, z, radius))):
        raise ValueError("A route needs numbers for x and z.")
    poi_id = raw.get("poiId")
    return {
        "x": round(x, 2),
        "z": round(z, 2),
        "name": _text(raw.get("name"), 80) or "",
        "category": _text(raw.get("category"), 20) or "custom",
        "poiId": poi_id if isinstance(poi_id, int) else None,
        "radius_m": radius,
        "jobKey": _text(raw.get("jobKey"), 120),
        "jobStage": _text(raw.get("jobStage"), 20),
        "jobType": _text(raw.get("jobType"), 20),
    }


def job_waypoint(
    active: dict[str, Any] | None,
    quest: dict[str, Any] | None,
    lap: dict[str, Any],
    job_live: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Where the current job or quest wants you next, or None while there is nothing to route to."""
    if active:
        kind = str(active.get("job_type") or "courier")
        stage = str(active.get("stage") or "")
        if stage == "on_lap":
            if kind != "taxi" or lap.get("armed") or (job_live or {}).get("lap_armed"):
                return None
            return clean_waypoint(
                {**TAXI_GATE, "jobKey": f"{active['id']}:to_gate", "jobStage": "to_gate", "jobType": "taxi"}
            )
        stage = "to_dropoff" if stage == "to_dropoff" else "to_pickup"
        stop = active.get("dropoff" if stage == "to_dropoff" else "pickup")
        if not stop:
            return None
        return clean_waypoint(
            {
                **stop,
                "poiId": stop.get("poi_id"),
                "radius_m": max(float(stop.get("radius_m") or 0), 75),
                "jobKey": f"{active['id']}:{stage}",
                "jobStage": stage,
                "jobType": kind if kind in ("taxi", "passenger") else "courier",
            }
        )
    if quest:
        if quest.get("kind") == "btg_lap" and (lap.get("armed") or lap.get("active")):
            return None
        return clean_waypoint(
            {
                "x": quest["target_x"],
                "z": quest["target_z"],
                "name": quest.get("target_name") or quest.get("title"),
                "category": "quest",
                "radius_m": max(float(quest.get("target_radius_m") or 0), 75),
                "jobKey": f"quest:{quest['quest_id']}:{quest.get('current_stop_idx') or 0}",
                "jobStage": "quest",
                "jobType": "quest",
            }
        )
    return None


class SharedRoute:
    def __init__(self) -> None:
        self.waypoint: dict[str, Any] | None = None
        self.seq = 0
        self._job: dict[str, Any] | None = None

    def snapshot(self) -> dict[str, Any]:
        return {"waypoint": self.waypoint, "seq": self.seq}

    def set(self, waypoint: dict[str, Any] | None) -> bool:
        """Returns whether this is a different route than before."""
        new = clean_waypoint(waypoint) if waypoint is not None else None
        if _same(new, self.waypoint):
            return False
        self.waypoint = new
        self.seq += 1
        return True

    def show_job(self) -> bool:
        return self._job is not None and self.set(self._job)

    def follow(self, job: dict[str, Any] | None, car: dict[str, Any] | None) -> bool:
        """Once per telemetry frame: a new job stop, the end of a job, or arriving at your own pin."""
        if not _same(job, self._job):
            self._job = job
            if job is not None:
                return self.set(job)
            if self.waypoint and self.waypoint["jobKey"]:
                return self.set(None)
        wp = self.waypoint
        if wp and not wp["jobKey"] and car:
            away = math.hypot(wp["x"] - float(car.get("x") or 0.0), wp["z"] - float(car.get("z") or 0.0))
            if away <= max(28.0, wp["radius_m"]):
                return self.set(self._job)
        return False
