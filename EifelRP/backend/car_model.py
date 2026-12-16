"""
EifelRP — Turns ACE's car meshes into something the phone can draw
===================================================================
`build_scene` reads a car's `.actor` file: body, cabin, wheels, and every part it can take, with the
bone each part hangs on and the bones it replaces. `build_mesh` packs one mesh small enough for a phone
and bakes paint masks, colour maps and ambient occlusion into its vertices, so no textures are sent
except stickers.

ACE's axes: x to the car's left, y up, z forward, metres. Matrices are stored row by row for row
vectors, which is the same memory layout WebGL expects.
"""

from __future__ import annotations

import base64
from collections.abc import Callable
import json
import math
import struct
from typing import Any

from backend.car_files import Archive, Image, Message, load_texture, norm, packed_ints, png
from backend.visible_cargo import is_cargo_part

MAX_BODY = 62000  # vertices; indices are 16 bits, so never above 65535
MAX_CABIN = 24000
MAX_PART = 30000
BAKE_SIZE = 256
DECAL_SIZE = 512
IDENTITY = (1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0)
CORNERS = (("LF", 1.0), ("RF", -1.0), ("LR", 1.0), ("RR", -1.0))
# CarPartType numbers from 500 up are mechanical: an engine or gearbox sits out of sight.
MECHANICAL = 500
HIDDEN_BATCHES = ("INT_WINDSHIELD", "INT_WINDOWS", "INT_GLASS", "BLUR")


def multiply(a: Any, b: Any) -> tuple[float, ...]:
    return tuple(sum(a[r * 4 + k] * b[k * 4 + c] for k in range(4)) for r in range(4) for c in range(4))


def transform(info: Message) -> tuple[float, ...]:
    """A TransformData message: scale, then turn by degrees around z, x and y, then move."""
    px, py, pz = info.vector(1)
    rx, ry, rz = (math.radians(v) for v in info.vector(2))
    scale = info.vector(3, 0.0)
    if not any(scale):
        scale = (1.0, 1.0, 1.0)
    sx, cx, sy, cy, sz, cz = math.sin(rx), math.cos(rx), math.sin(ry), math.cos(ry), math.sin(rz), math.cos(rz)
    out = (scale[0], 0, 0, 0, 0, scale[1], 0, 0, 0, 0, scale[2], 0, 0, 0, 0, 1.0)
    out = multiply(out, (cz, sz, 0, 0, -sz, cz, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1))
    out = multiply(out, (1, 0, 0, 0, 0, cx, sx, 0, 0, -sx, cx, 0, 0, 0, 0, 1))
    out = multiply(out, (cy, 0, -sy, 0, 0, 1, 0, 0, sy, 0, cy, 0, 0, 0, 0, 1))
    return (*out[:12], out[12] + px, out[13] + py, out[14] + pz, 1.0)


class Skeleton:
    """Bone places of one mesh, in car space."""

    def __init__(self, lod: Message) -> None:
        self.names: list[str] = []
        self.parent: dict[str, str] = {}
        self.place: dict[str, tuple[float, ...]] = {}
        for bone in lod.subs(12):
            name, parent, matrix = bone.text(1), bone.text(2), bone.sub(3)
            local = tuple(matrix.float(i) for i in range(1, 17))
            self.names.append(name)
            self.parent[name] = parent
            self.place[name] = multiply(local, self.place[parent]) if parent in self.place else local

    def line(self, name: str) -> list[str]:
        """The bone and everything above it."""
        found: list[str] = []
        while name and name not in found:
            found.append(name)
            name = self.parent.get(name, "")
        return found


def pick_lod(mesh: Message, most: int) -> Message:
    """The finest level of detail with at most `most` vertices; the coarsest when none is small enough."""
    lods = [Message(raw) for raw in mesh.all(5)]
    if not lods:
        raise ValueError("mesh has no geometry")
    return next((lod for lod in lods if len(lod.raw(5)) // 12 <= most), lods[-1])


# --- The car as a list of things to draw ---
class _Scene:
    def __init__(self, archive: Archive, car: str) -> None:
        self.archive, self.car = archive, car
        self.meshes: list[dict[str, Any]] = []
        self._known: dict[str, int] = {}
        self.skeletons: list[Skeleton] = []
        self.replaced: set[str] = set()

    def mesh(self, path: str, most: int, design: dict[str, str] | None = None, *, main: bool = False) -> int | None:
        if path not in self.archive:
            return None
        swap = {k: v for k, v in (design or {}).items() if v in self.archive}
        key = json.dumps([norm(path), most, swap], sort_keys=True)
        if key not in self._known:
            self._known[key] = len(self.meshes)
            self.meshes.append({"path": norm(path), "most": most, "swap": swap, "main": main})
        return self._known[key]

    def bone(self, name: str) -> tuple[tuple[float, ...], list[str]]:
        for skeleton in self.skeletons:
            if name in skeleton.place:
                return skeleton.place[name], skeleton.line(name)
        return IDENTITY, []

    def item(self, mesh: int | None, bone: str = "", place: tuple[float, ...] = IDENTITY) -> list[dict[str, Any]]:
        if mesh is None:
            return []
        at, line = self.bone(bone)
        return [{"mesh": mesh, "at": [round(v, 5) for v in multiply(place, at)], "line": line}]


def read_design(archive: Archive, path: str) -> tuple[dict[str, str], dict[str, str]]:
    """A design file: which material each slot gets, and the first factory colour of each material."""
    swap: dict[str, str] = {}
    paint: dict[str, str] = {}
    if path in archive:
        for entry in Message(archive.read(path)).subs(3):
            material = entry.text(3)
            if not material:
                continue
            swap[entry.text(1).upper()] = norm(material)
            colours = entry.sub(6).all(4)
            if colours:
                paint[norm(material)] = colours[0].decode("utf-8", "replace")
    return swap, paint


def oem_colour(archive: Archive, path: str) -> dict[str, Any] | None:
    if path not in archive:
        return None
    info = Message(archive.read(path))
    rgb = info.vector(3)
    return {"rgb": [round(v, 4) for v in rgb], "metal": round(info.float(4), 3), "rough": round(info.float(5, 0.4), 3)}


def read_paints(archive: Archive, states: list[Message]) -> dict[str, Any]:
    """Colours from `material path + three channels` messages, as presets and saved cars store them. The first is the paint."""
    paints = {}
    for state in states:
        material, channel = norm(state.text(1)), state.sub(2)
        if not material or not channel.fields:
            continue
        colour = oem_colour(archive, channel.text(10)) if channel.text(10) else None
        if colour is None and channel.raw(1):
            rgb = [round(min(1.0, max(0.0, v)), 4) for v in channel.vector(1)]
            colour = {"rgb": rgb, "metal": round(channel.float(2), 3), "rough": round(channel.float(3, 0.4), 3)}
        if colour:
            paints[material] = colour
    return paints


def saved_look(archive: Archive, data: bytes) -> dict[str, Any]:
    """Paint, wheels and parts of a car saved in ACE (`SavedCars`), for `build_scene`'s lists."""
    car = Message(data).sub(2)
    states = [entry.sub(2) for group in (10, 20, 30) for part in car.subs(group) for entry in part.subs(3)]
    return {
        "paints": read_paints(archive, states),
        "rim": norm(car.sub(20).text(1)),
        "parts": [key for part in car.subs(30) if not is_cargo_part(key := norm(part.text(1)))],
    }


def build_scene(archive: Archive, car: str) -> dict[str, Any]:
    folder = f"content\\cars\\{car}\\"
    actor = Message(archive.read(f"{folder}{car}.actor")).sub(103)
    base, custom = actor.sub(12), actor.sub(13)
    scene = _Scene(archive, car)
    paints: dict[str, Any] = {}

    body, cabin = base.text(1), base.sub(10).text(1)
    for path, most in ((body, MAX_BODY), (cabin, MAX_CABIN)):
        if path in archive:
            # Every level of detail has the wheels and trims, but only the finest has all the bones.
            scene.skeletons.append(Skeleton(Message(Message(archive.read(path)).raw(5))))
    if not scene.skeletons:
        raise ValueError("this car has no body mesh")

    swap: dict[str, str] = {}
    designs = custom.all(9)
    if designs and (path := designs[0].decode("utf-8", "replace")) in archive:
        swap, first = read_design(archive, Message(archive.read(path)).text(1))
        paints |= {m: c for m, p in first.items() if (c := oem_colour(archive, p))}
    items = scene.item(scene.mesh(body, MAX_BODY, swap, main=True))
    items += scene.item(scene.mesh(cabin, MAX_CABIN, swap, main=True))
    names = {2: "TYRE_LF", 3: "TYRE_RF", 4: "TYRE_LR", 5: "TYRE_RR", 6: "WHEEL_LF", 7: "WHEEL_RF", 8: "WHEEL_LR",
             9: "WHEEL_RR", 11: "STEER_BASE", 30: "DISC_LF", 31: "DISC_RF", 32: "DISC_LR", 33: "DISC_RR",
             35: "SUSP_LF", 36: "SUSP_RF", 37: "SUSP_LR", 38: "SUSP_RR"}
    wheels = []
    for number, bone in names.items():
        entry = base.sub(number)
        found = scene.item(scene.mesh(entry.text(1), MAX_PART, swap), entry.text(2) or bone, transform(entry.sub(3)))
        (wheels if number < 10 else items).extend(found)

    # Wheels
    rims = []
    stock = norm(base.sub(6).text(1))
    default = ""
    for raw in custom.all(7) + custom.all(20):
        key = norm(raw.decode("utf-8", "replace"))
        if key not in archive:
            continue
        fit = Message(archive.read(key))
        put: list[dict[str, Any]] = []
        for rim_at, off_at, tyre_at, corners in ((1, 2, 3, CORNERS[:2]), (4, 5, 6, CORNERS[2:])):
            if fit.text(rim_at) not in archive:
                continue
            rim = Message(archive.read(fit.text(rim_at)))
            swap_rim, first = read_design(archive, rim.text(10))
            paints |= {m: c for m, p in first.items() if m not in paints and (c := oem_colour(archive, p))}
            tyre = fit.text(tyre_at)
            tyre = Message(archive.read(tyre)).text(7) if tyre in archive else ""
            if rim_at == 1 and norm(rim.text(5)) == stock:
                default = default or key
            for corner, side in corners:
                move = (*IDENTITY[:12], fit.float(off_at) * side, 0.0, 0.0, 1.0)
                put += scene.item(scene.mesh(rim.text(5 if side > 0 else 6), MAX_PART, swap_rim), f"WHEEL_{corner}", move)
                put += scene.item(scene.mesh(tyre, MAX_PART), f"TYRE_{corner}", move)
        if put:
            rims.append({"key": key, "label": Message(archive.read(fit.text(1))).text(11), "items": put})
    if not rims and wheels:
        rims.append({"key": "", "label": "", "items": wheels})

    # Parts
    parts = []
    for raw in custom.all(8) + custom.all(21):
        key = norm(raw.decode("utf-8", "replace"))
        if key not in archive or is_cargo_part(key):
            continue
        fit = Message(archive.read(key))
        if fit.text(1) not in archive:
            continue
        part = Message(archive.read(fit.text(1)))
        kind, bone = part.int(3), fit.text(3)
        design = part.all(7)
        swap_part: dict[str, str] = {}
        if design:
            swap_part, first = read_design(archive, design[0].decode("utf-8", "replace"))
            paints |= {m: c for m, p in first.items() if m not in paints and (c := oem_colour(archive, p))}
        shown = kind < MECHANICAL and part.text(5) in archive
        put = scene.item(scene.mesh(part.text(5), MAX_PART, swap_part), bone, transform(fit.sub(5))) if shown else []
        hides = [bone] if put and not fit.int(2) else []
        scene.replaced.update(hides)
        parts.append(
            {"key": key, "part": norm(fit.text(1)), "label": part.text(2), "brand": part.text(105), "type": kind, "hides": hides,
             "not_with": [norm(p.decode("utf-8", "replace")) for p in part.all(31)], "items": put}
        )

    # The first look the car is sold with: paint, and parts that are on it from the factory.
    fitted: list[str] = []
    presets = [p.decode("utf-8", "replace") for p in custom.all(11)]
    if presets and presets[0] in archive:
        preset = Message(archive.read(presets[0]))
        paints |= read_paints(archive, preset.subs(8))
        known = {p["key"] for p in parts}
        fitted = [k for entry in preset.subs(10) if (k := norm(entry.text(1))) in known]

    for thing in [*items, *(i for r in rims for i in r["items"]), *(i for p in parts for i in p["items"])]:
        thing["line"] = [b for b in thing["line"] if b in scene.replaced]
    return {
        "car": car, "meshes": scene.meshes, "replaced": sorted(scene.replaced), "items": items, "rims": rims,
        "parts": parts, "paints": paints, "rim": default or (rims[0]["key"] if rims else ""), "fitted": fitted,
    }


# --- One mesh ---
class Material:
    """The few things of an ACE material that matter for a small picture."""

    def __init__(self, archive: Archive, path: str) -> None:
        self.values: dict[str, Message] = {}
        self.maps: dict[str, str] = {}
        self.kind = ""
        self.blend = 0
        chain, seen = [], set()
        while path in archive and norm(path) not in seen:
            seen.add(norm(path))
            data = Message(archive.read(path))
            chain.append(data)
            path = data.text(20)
        for data in reversed(chain):
            self.kind = data.text(1) or self.kind
            self.blend = data.int(2, self.blend)
            for number in (4, 21):
                self.values.update((e.text(1), e.sub(2)) for e in data.subs(number))
            for number in (5, 22):
                self.maps.update((e.text(1), e.sub(2).text(2)) for e in data.subs(number))
        self.maps = {k: v for k, v in self.maps.items() if v in archive}
        # Shared textures are small repeating patterns such as wood and cloth: too fine for a vertex, so only their colour counts.
        self.patterns = {k: v for k, v in self.maps.items() if "\\common_assets\\" in norm(v)}
        for name in self.patterns:
            del self.maps[name]

    def number(self, name: str, default: float = 0.0) -> float:
        return self.values[name].float(1, 0.0) if name in self.values else default

    def colour(self, name: str, default: tuple[float, ...]) -> tuple[float, ...]:
        return self.values[name].vector(4) if name in self.values else default


def _linear(value: int) -> float:
    v = value / 255.0
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


LINEAR = [_linear(i) for i in range(256)]


def _to_srgb(value: float) -> int:
    value = min(1.0, max(0.0, value))
    return round(255 * (12.92 * value if value <= 0.0031308 else 1.055 * value ** (1 / 2.4) - 0.055))


class Surface:
    """
    Colour of a material at any texture coordinate: base colour and colour map, then up to three layers.
    The layers lie where the mask's red, green and blue say. Red is the main paint, the one players choose.
    """

    def __init__(self, material: Material, load: Callable[[str], Image | None]) -> None:
        def get(name: str) -> Image | None:
            return load(material.maps[name]) if name in material.maps else None

        def tinted(name: str, colour: tuple[float, ...]) -> tuple[float, ...]:
            path = material.patterns.get(f"{name}_BaseColorMap") or (name != "Base" and material.maps.get(f"{name}_BaseColorMap"))
            image = load(path) if path and material.number(f"{name}_HasBaseColorMap") > 0.5 else None
            return tuple(c * a for c, a in zip(colour, image.average())) if image else colour

        self.base = tinted("Base", material.colour("Base_Basecolor", (0.2, 0.2, 0.2)))
        self.map = get("Base_BaseColorMap") if material.number("Base_HasBaseColorMap") else None
        constant = material.number("Splatmap_UseConstant") > 0.5
        self.mask = None if constant else get("SpatMap")
        self.occlusion = get("Base_AmbientOcclusionMap") or get("AmbientOcclusionMap")
        self.weights = material.colour("Splatmap_Constant", (0.0, 0.0, 0.0)) if constant else (0.0, 0.0, 0.0)
        self.layers = []
        for channel, name in enumerate(("Red", "Green", "Blue")):
            if material.number(f"{name}_Enable") > 0.5 and (self.mask or self.weights[channel] > 0.0):
                replace = material.number(f"{name}OverrideReplace_BaseColor") > 0.5
                times = material.number(f"{name}OverrideMultiply_BaseColor") > 0.5
                colour = tinted(name, material.colour(f"{name}_Basecolor", (0.0, 0.0, 0.0))) if replace or times else None
                self.layers.append((channel, colour, replace))
        # Without a red layer the paint is the base colour itself.
        red = next((layer for layer in self.layers if layer[0] == 0), None)
        self.red = red is not None
        self.paint = red[1] if red and red[1] and red[2] else self.base

    def at(self, u: float, v: float) -> tuple[float, float, float, float]:
        """Linear colour, and how much of it is the paint, which the phone can change."""
        r, g, b = self.base
        paint = 0.0 if self.red else 1.0
        if self.map:
            mr, mg, mb, _ = self.map.at(u, v)
            r, g, b = r * LINEAR[mr], g * LINEAR[mg], b * LINEAR[mb]
        if self.layers:
            weights = [m / 255.0 for m in self.mask.at(u, v)] if self.mask else self.weights
            for channel, layer, replace in self.layers:
                amount = weights[channel]
                if amount <= 0.0:
                    continue
                if layer:
                    tr, tg, tb = layer if replace else (r * layer[0], g * layer[1], b * layer[2])
                    r, g, b = r + (tr - r) * amount, g + (tg - g) * amount, b + (tb - b) * amount
                if channel == 0:
                    paint = amount
                elif replace:
                    paint *= 1.0 - amount
        return r, g, b, paint

    def shade(self, u: float, v: float) -> float:
        return self.occlusion.at(u, v)[0] / 255.0 if self.occlusion else 1.0


def _look(name: str, material: Material, surface: Surface) -> dict[str, Any]:
    """How the phone should draw a batch, by its material."""
    upper = name.upper()
    layer = "Red" if surface.red else "Base"
    rough = material.number(f"{layer}_Roughness")
    out: dict[str, Any] = {
        "metal": round(material.number(f"{layer}_Metalness"), 2),
        "rough": round(rough, 2) if rough > 0.0 else 0.5,  # zero means that a texture decides
        "alpha": 1.0,
    }
    if upper.startswith("MIRROR"):
        out.update(metal=1.0, rough=0.05, mirror=True)
    elif "GLASS" in material.kind.upper() or "WINDOW" in upper and material.blend == 2:
        out.update(metal=0.0, rough=0.05, alpha=0.5 if "WINDOW" in upper else 0.3, glass=True)
    elif "SKIN" in upper:
        out["coat"] = 1
    elif material.kind == "VehicleLight":
        out.update(metal=0.6, rough=0.25)
    return out


def _decal(material: Material, surface: Surface, load: Callable[[str], Image | None]) -> str | None:
    """A sticker sheet as a small PNG: colour from the surface, outline from the opacity map."""
    opacity = load(material.maps.get("Base_OpacityMap", ""))
    if opacity is None:
        return None
    w, h = opacity.width, opacity.height
    out = bytearray(w * h * 4)
    known: dict[tuple[float, ...], bytes] = {}
    for y in range(h):
        for x in range(w):
            p = (y * w + x) * 4
            alpha = opacity.data[p]
            if alpha:
                rgb = surface.at((x + 0.5) / w, (y + 0.5) / h)[:3]
                if rgb not in known:
                    known[rgb] = bytes(_to_srgb(v) for v in rgb)
                out[p : p + 4] = known[rgb] + bytes((alpha,))
    return base64.b64encode(png(Image(w, h, out), alpha=True)).decode("ascii")


def build_mesh(archive: Archive, spec: dict[str, Any], replaced: list[str]) -> bytes:
    """
    One mesh for the phone: "ERM1", header length, JSON header, vertices, indices.
    Vertex, 16 bytes: position 3 x int16 and 2 spare bytes, normal 3 x int8, occlusion uint8, sRGB colour and paint share 4 x uint8.
    Stickers get their texture coordinates in a second block of 2 x float per vertex.
    """
    lod = pick_lod(Message(archive.read(spec["path"])), spec["most"])
    positions = struct.unpack(f"<{len(lod.raw(5)) // 4}f", lod.raw(5))
    normals = struct.unpack(f"<{len(lod.raw(6)) // 4}f", lod.raw(6))
    coords = struct.unpack(f"<{len(lod.raw(7)) // 4}f", lod.raw(7))
    indices = packed_ints(lod.raw(11))
    count = len(positions) // 3
    if not 0 < count <= 65535 or len(normals) != count * 3 or (indices and max(indices) >= count):
        raise ValueError("mesh does not fit")
    if len(coords) != count * 2:
        coords = (0.0,) * (count * 2)

    # Which replaceable bones each vertex hangs under.
    under: list[int] | None = None
    sets: list[list[str]] = [[]]
    if spec.get("main") and lod.raw(10):
        skeleton = Skeleton(lod)
        wanted = set(replaced)
        per_bone = []
        for name in skeleton.names:
            found = [b for b in skeleton.line(name) if b in wanted]
            if found not in sets:
                sets.append(found)
            per_bone.append(sets.index(found))
        bones = struct.unpack(f"<{count * 4}f", lod.raw(10))
        weights = struct.unpack(f"<{count * 4}f", lod.raw(9))
        under = []
        for i in range(0, count * 4, 4):
            four = weights[i : i + 4]
            bone = int(bones[i + four.index(max(four))])
            under.append(per_bone[bone] if 0 <= bone < len(per_bone) else 0)

    images: dict[tuple[str, int], Image | None] = {}

    def loader(size: int) -> Callable[[str], Image | None]:
        def load(path: str) -> Image | None:
            key = (norm(path), size)
            if key not in images:
                try:
                    images[key] = load_texture(archive, path, size) if path in archive else None
                except (ValueError, KeyError, IndexError):
                    images[key] = None
            return images[key]
        return load

    colour = bytearray(b"\x80\x80\x80\xff" * count)
    shade = bytearray(b"\xff" * count)
    order: list[int] = []
    groups: list[dict[str, Any]] = []
    stickers = False
    for batch in lod.subs(4):
        name, start, size = batch.text(1), batch.int(2), batch.int(3)
        upper = name.upper()
        if any(word in upper for word in HIDDEN_BATCHES):
            continue
        path = spec["swap"].get(upper) or norm(batch.text(4))
        material = Material(archive, path)
        sticker = "Base_OpacityMap" in material.maps and "DECAL" in upper and upper.startswith("EXT")
        if material.blend == 2 and "DECAL" in upper and not sticker:
            continue
        surface = Surface(material, loader(DECAL_SIZE if sticker else BAKE_SIZE))
        look = _look(name, material, surface)
        look["material"] = path
        look["base"] = [round(v, 4) for v in surface.paint]
        if sticker:
            sheet = _decal(material, surface, loader(DECAL_SIZE))
            if sheet is None:
                continue
            look["sheet"] = sheet
            stickers = True
        tris = indices[start : start + size]
        for i in set(tris):
            u, v = coords[i * 2], coords[i * 2 + 1]
            r, g, b, left = (0.6, 0.62, 0.65, 0.0) if "mirror" in look else surface.at(u, v)
            colour[i * 4 : i * 4 + 4] = bytes((_to_srgb(r), _to_srgb(g), _to_srgb(b), round(left * 255)))
            shade[i] = round(surface.shade(u, v) * 255)
        split: dict[int, list[int]] = {}
        if under is None:
            split[0] = tris
        else:
            for t in range(0, len(tris) - 2, 3):
                split.setdefault(under[tris[t]], []).extend(tris[t : t + 3])
        for which, some in split.items():
            groups.append({**look, "start": len(order), "count": len(some), "under": sets[which]})
            order += some

    lows = [min(positions[a::3]) for a in range(3)]
    highs = [max(positions[a::3]) for a in range(3)]
    centre = [(a + b) / 2 for a, b in zip(lows, highs)]
    scale = max((b - a) / 2 for a, b in zip(lows, highs)) or 1.0
    factor = 32767 / scale
    cx, cy, cz = centre
    pack = struct.Struct("<3h2x3bB4B").pack
    vertices = bytearray()
    for i in range(count):
        a = i * 3
        b = i * 4
        vertices += pack(
            round((positions[a] - cx) * factor), round((positions[a + 1] - cy) * factor), round((positions[a + 2] - cz) * factor),
            *(max(-127, min(127, round(n * 127))) for n in normals[a : a + 3]), shade[i], *colour[b : b + 4],
        )
    header = {"vertices": count, "indices": len(order), "centre": [round(v, 5) for v in centre], "scale": scale / 32767,
              "low": lows, "high": highs, "groups": groups, "coords": stickers}
    head = json.dumps(header, separators=(",", ":")).encode()
    head += b" " * (-len(head) % 4)
    uv = struct.pack(f"<{count * 2}f", *coords) if stickers else b""
    return b"ERM1" + struct.pack("<I", len(head)) + head + bytes(vertices) + uv + struct.pack(f"<{len(order)}H", *order)
