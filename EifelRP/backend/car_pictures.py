"""
EifelRP — Car pictures and the 3D car, made from the player's own game
=======================================================================
ACE renders a studio picture of every car and ships it inside `content.kspkg`. This module copies those
pictures (and, for the Shop, the car's meshes) into `data/car_pictures/`, which is never committed or
shared. Without the game, the page gets an empty list and looks as it did before.

All the decoding happens in a separate low-priority process, one at a time, because the server
also writes files the game reads on a tight schedule.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import TYPE_CHECKING, Any

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.car_catalog import CAR_CATALOG, base_car, match_catalog_car, normalize_car_name
from backend.car_files import Archive, Message, Texture, find_archive, load_texture, norm, png, write_file

if TYPE_CHECKING:
    from backend.ws_server import HttpRequest, LocalAppServer

PICTURES_VERSION = 1
MODELS_VERSION = 3  # raise it when car_model.py changes what it makes
CROP = (32, 224, 960, 480)  # every studio picture has the car inside this part of its 1024 x 1024
MODELS_KEPT = 12  # about 5 MB each
WAIT_S = 45.0
FOLDER = re.compile(r"[a-z0-9_]{1,80}")

# Catalogue cars whose game folder is named too differently to be matched by its words.
FOLDERS = {
    "alfa_giulia_sprint_gta": "ks_alfa_romeo_giulia_gta_sprint",
    "alfa_junior_veloce": "ks_alfa_romeo_junior",
    "vw_golf_8_gti_cs": "ks_volkswagen_golf_gti_mk8",
    "porsche_718_gt4_cs": "ks_porsche_718_cayman_gt4_cs_mr",
    "maserati_gt2": "ks_maserati_mc20_gt2",
    "lambo_huracan_gt3_evo2": "ks_lamborghini_huracan_st_evo2",
}


# --- Which game folder belongs to which car ---
def map_catalog(folders: Iterable[str]) -> dict[str, str]:
    """Catalogue id -> game folder, for every catalogue car the game has."""
    folders = sorted(folders)
    found = {cid: folder for cid, folder in FOLDERS.items() if folder in folders}
    for folder in folders:
        if folder in FOLDERS.values():
            continue
        entry = match_catalog_car(folder.removeprefix("ks_").replace("_", " "))
        if entry:
            found.setdefault(entry["id"], folder)
    return found


def folder_for(car: str, mapping: dict[str, str], folders: Iterable[str]) -> str | None:
    """The game folder of a catalogue id, a `custom:` id (cars outside the catalogue), or a folder name."""
    folders = set(folders)
    if car in mapping:
        return mapping[car]
    if car in folders:
        return car
    if not car.startswith("custom:"):
        return None
    words = set(normalize_car_name(car[7:]).split())
    best = [f for f in sorted(folders) if words and (
        (own := set(f.removeprefix("ks_").split("_"))) <= words or words <= own)]
    return best[0] if len(best) == 1 else None


def find_thumbnail(archive: Archive, folder: str) -> str | None:
    """The studio picture of the car as it is sold; any other preset when that one has none."""
    start = f"content\\cars\\{folder}\\generated\\thumbnails\\"
    names = sorted(n for n in archive.files if n.startswith(start) and n.endswith(".texture"))
    first = ""
    actor = f"content\\cars\\{folder}\\{folder}.actor"
    if actor in archive:
        try:
            custom = Message(archive.read(actor)).sub(103).sub(13)
            stems = [norm(custom.text(n)).rsplit("\\", 1)[-1].rsplit(".", 1)[0] for n in (10, 11)]
            first = f"{start}{folder}-{'-'.join(stems)}.texture"
        except (ValueError, IndexError):
            pass
    for name in sorted(names, key=lambda n: n != first):
        if f"{name}mips" not in archive:
            continue
        try:
            info = Texture(archive.read(name))
        except (ValueError, IndexError):
            continue
        # Pictures left over from older versions of a car are plain pixels, often in another size.
        if info.tile_w and (info.width, info.height) == (1024, 1024):
            return name
    return None


# --- The worker process ---
def make_pictures(archive: Archive, out: Path) -> None:
    folders = {n.split("\\")[2] for n in archive.files if "\\generated\\thumbnails\\" in n}
    for folder in sorted(folders):
        target = out / f"{folder}.png"
        if target.exists():
            continue
        try:
            name = find_thumbnail(archive, folder)
            if name:
                write_file(target, png(load_texture(archive, name, crop=CROP)))
        except (ValueError, IndexError, KeyError) as exc:
            print(f"{folder}: {exc!r}", file=sys.stderr)
    write_file(out / "done", b"")


def make_model(archive: Archive, out: Path, folder: str) -> None:
    from backend.car_model import build_mesh, build_scene

    scene_file = out / "scene.json"
    if scene_file.is_file():
        scene = json.loads(scene_file.read_text("utf-8"))
    else:
        scene = build_scene(archive, folder)
        write_file(scene_file, json.dumps(scene, separators=(",", ":")).encode())
    # What the car wears first, so the phone can draw it while the rest is still being made.
    worn = [*scene["items"], *(i for r in scene["rims"] if r["key"] == scene["rim"] for i in r["items"])]
    order = list(dict.fromkeys([i["mesh"] for i in worn] + list(range(len(scene["meshes"])))))
    for number in order:
        target = out / f"{number}.mesh"
        if target.exists():
            continue
        try:
            data = build_mesh(archive, scene["meshes"][number], scene["replaced"])
        except (ValueError, IndexError, KeyError) as exc:
            print(f"{scene['meshes'][number]['path']}: {exc!r}", file=sys.stderr)
            data = b""
        write_file(target, data)
    write_file(out / "done", b"")


def make_look(archive: Archive, target: Path, data: bytes) -> None:
    from backend.car_model import saved_look

    write_file(target, json.dumps(saved_look(archive, data), separators=(",", ":")).encode())


def worker(args: list[str]) -> None:
    job, archive_path, cache, *rest = args
    folder = Path(cache)
    archive = Archive(Path(archive_path), folder / "index.json")
    if job == "pictures":
        make_pictures(archive, folder / "pictures")
    elif job == "model":
        make_model(archive, folder / "models" / rest[0], rest[0])
    elif job == "look":
        make_look(archive, folder / "looks" / f"{rest[0]}.json", sys.stdin.buffer.read())


# --- The server's side ---
class CarPictures:
    def __init__(self, root: Path, archive: Path | None = None) -> None:
        self.root = root
        self.archive = archive or find_archive()
        self.cache: Path | None = None
        self._jobs: dict[str, asyncio.Task[None]] = {}
        self._one_at_a_time = asyncio.Semaphore(1)
        self._tried: set[str] = set()
        if self.archive and self.archive.is_file():
            stat = self.archive.stat()
            stamp = f"v{PICTURES_VERSION}{MODELS_VERSION}-{stat.st_size:x}-{int(stat.st_mtime):x}"
            self.cache = root / stamp

    def add_routes(self, server: LocalAppServer, saved_cars: Any) -> None:
        """`saved_cars()` gives the cars saved in ACE by guid, each with its raw `data`."""
        self._saved_cars = saved_cars
        server.add_route("GET", "/api/car-pictures", self._api_list)
        server.add_route("GET", "/api/car-picture/{car}", self._api_picture)
        server.add_route("GET", "/api/car-model/{car}", self._api_model)
        server.add_route("GET", "/api/car-mesh/{car}/{number}", self._api_mesh)

    # Jobs
    def start(self, key: str, *args: str, data: bytes = b"") -> asyncio.Task[None] | None:
        """Run one worker job; asking again while it runs joins it, and a job that failed is not repeated."""
        running = self._jobs.get(key)
        if running and not running.done():
            return running
        if key in self._tried or not self.cache:
            return None
        self._tried.add(key)
        self._jobs[key] = asyncio.create_task(self._run(list(args), data))
        return self._jobs[key]

    async def _run(self, args: list[str], data: bytes) -> None:
        async with self._one_at_a_time:
            self._clean_up()
            flags = 0
            if sys.platform == "win32":
                flags = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
            process = await asyncio.create_subprocess_exec(
                sys.executable, str(Path(__file__).resolve()), args[0], str(self.archive), str(self.cache), *args[1:],
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
                creationflags=flags,
            )
            try:
                _out, err = await process.communicate(data)
            except asyncio.CancelledError:
                process.kill()
                raise
            if err.strip():
                print(f"[Car pictures] {err.decode('utf-8', 'replace').strip().splitlines()[-1]}")

    def _clean_up(self) -> None:
        """Drop what an older game version left, and the car models used longest ago."""
        assert self.cache
        self.cache.mkdir(parents=True, exist_ok=True)
        for old in self.root.glob("v*-*-*"):
            if old != self.cache and old.is_dir():
                shutil.rmtree(old, ignore_errors=True)
        models = sorted((self.cache / "models").glob("ks_*"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in models[MODELS_KEPT:]:
            shutil.rmtree(old, ignore_errors=True)
            self._tried.discard(f"model {old.name}")

    async def _wait_for(self, path: Path, job: asyncio.Task[None] | None) -> bool:
        """Until the worker has written the file, or has ended without it."""
        for _ in range(int(WAIT_S / 0.1)):
            if path.is_file():
                return True
            if job is None or job.done():
                return path.is_file()
            await asyncio.sleep(0.1)
        return False

    # Cars
    def _pictures(self) -> dict[str, Path]:
        """Game folder -> picture, as far as they are made."""
        if not self.cache:
            return {}
        return {p.stem: p for p in (self.cache / "pictures").glob("*.png")}

    def _folder(self, car: str) -> str | None:
        made = self._pictures()
        return folder_for(car, map_catalog(made), made)

    # Endpoints
    async def _api_list(self, _req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        """Which cars have a picture. `working` means more are on their way."""
        if not self.cache:
            return 200, {"found": False, "working": False, "cars": {}}
        job = None
        if not (self.cache / "pictures" / "done").is_file():
            job = self.start("pictures", "pictures")
        made = self._pictures()
        return 200, {
            "found": True,
            "working": bool(job and not job.done()),
            "version": self.cache.name,
            "cars": map_catalog(made),
            "folders": sorted(made),
        }

    async def _api_picture(self, _req: HttpRequest, params: dict[str, str]) -> tuple[int, Any]:
        from backend.ws_server import BinaryReply

        folder = self._folder(params["car"].replace("%3A", ":"))
        if not folder:
            return 404, {"error": "No picture of this car"}
        return 200, BinaryReply(self._pictures()[folder].read_bytes(), "image/png")

    async def _api_model(self, req: HttpRequest, params: dict[str, str]) -> tuple[int, Any]:
        """Everything the phone needs to put the car together; `?guid=` adds how a saved car looks."""
        folder = self._folder(params["car"].replace("%3A", ":"))
        if not folder or not self.cache:
            return 404, {"error": "No 3D model of this car"}
        out = self.cache / "models" / folder
        if (out / "done").is_file():
            os.utime(out)  # used now, so it is kept
            job = None
        else:
            job = self.start(f"model {folder}", "model", folder)
        if not await self._wait_for(out / "scene.json", job):
            return 404, {"error": "No 3D model of this car"}
        scene = json.loads((out / "scene.json").read_text("utf-8"))
        keep = ("key", "label", "brand", "type", "hides", "not_with", "items")
        return 200, {
            "car": folder,
            "version": self.cache.name,
            "items": scene["items"],
            "rims": scene["rims"],
            "parts": [{k: p[k] for k in keep} for p in scene["parts"]],
            "paints": scene["paints"],
            "rim": scene["rim"],
            "fitted": scene["fitted"],
            "saved": await self._look((req.query.get("guid") or [""])[0], folder),
        }

    async def _look(self, guid: str, folder: str) -> dict[str, Any] | None:
        car = self._saved_cars().get(guid) if guid else None
        if not car or not car.get("data") or base_car(car.get("folder")) != folder:
            return None
        assert self.cache
        key = hashlib.sha1(car["data"]).hexdigest()[:16]
        path = self.cache / "looks" / f"{key}.json"
        if not path.is_file():
            await self._wait_for(path, self.start(f"look {key}", "look", key, data=car["data"]))
        return json.loads(path.read_text("utf-8")) if path.is_file() else None

    async def _api_mesh(self, _req: HttpRequest, params: dict[str, str]) -> tuple[int, Any]:
        from backend.ws_server import BinaryReply

        folder, number = params["car"], params["number"]
        if not self.cache or not FOLDER.fullmatch(folder) or not number.isascii() or not number.isdigit():
            return 404, {"error": "No such mesh"}
        path = self.cache / "models" / folder / f"{int(number)}.mesh"
        if not await self._wait_for(path, self._jobs.get(f"model {folder}")) or not path.stat().st_size:
            return 404, {"error": "No such mesh"}
        return 200, BinaryReply(path.read_bytes(), "application/octet-stream")


if __name__ == "__main__":
    worker(sys.argv[1:])
