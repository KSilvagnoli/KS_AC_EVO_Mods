"""
EifelRP — Reads the player's own game files for car pictures and the 3D car
===========================================================================
Finds the installed game, reads single files out of `content.kspkg`, and decodes the block-compressed
textures ACE stores. Standard library only, and it never writes to the game folder.

Formats (evidence in research/car_pictures.md):
- Everything except textures and meshes' vertex blobs is protobuf.
- `x.texture` describes the pixels in `x.texturemips`. Large textures are cut into 64 KB tiles.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import struct
import sys
from typing import Any
import zlib

ARCHIVE = "content.kspkg"
GAME_DIR = "Assetto Corsa EVO"
KEY = (0x9F9721A97D1135C1).to_bytes(8, "little")
TABLE_SIZE = 0x4000000
ENTRY = 256
MASKED = 0x100
TILE = 65536
KEEP = (
    ".actor", ".mesh", ".compatiblepart", ".carpart", ".compatiblerim", ".rimmesh", ".tyremesh", ".material",
    ".design", ".cardesign", ".visualcarpreset", ".oemmultilayercolor", ".texture", ".texturemips",
)


# --- Finding the game ---
def _steam_folders() -> list[Path]:
    if sys.platform != "win32":
        return []
    import winreg

    found = []
    for hive, key, value in (
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
    ):
        try:
            with winreg.OpenKey(hive, key) as handle:
                steam = Path(winreg.QueryValueEx(handle, value)[0])
        except OSError:
            continue
        found.append(steam)
        try:
            text = (steam / "steamapps" / "libraryfolders.vdf").read_text("utf-8", "replace")
        except OSError:
            continue
        found += [Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', text)]
    return found


def find_archive() -> Path | None:
    """`content.kspkg` of the installed game: EIFELRP_ACE_FOLDER first, then every Steam library."""
    folders = [Path(p) for p in (os.environ.get("EIFELRP_ACE_FOLDER"),) if p]
    folders += [lib / "steamapps" / "common" / GAME_DIR for lib in _steam_folders()]
    return next((f / ARCHIVE for f in folders if (f / ARCHIVE).is_file()), None)


# --- The archive ---
def unmask(data: bytes) -> bytes:
    size = len(data)
    if not size:
        return data
    pad = (KEY * (size // 8 + 1))[:size]
    return (int.from_bytes(data, "little") ^ int.from_bytes(pad, "little")).to_bytes(size, "little")


def norm(path: str) -> str:
    return path.replace("/", "\\").lower()


class Archive:
    """Reads files by path. The list of car files is kept in `index` so it is only built once per game version."""

    def __init__(self, path: Path, index: Path | None = None) -> None:
        self.path = path
        self.files: dict[str, list[int]] = {}
        if index and index.is_file():
            try:
                self.files = json.loads(index.read_text("utf-8"))
            except (OSError, ValueError):
                self.files = {}
        if not self.files:
            self.files = self._list()
            if index:
                write_file(index, json.dumps(self.files, separators=(",", ":")).encode())

    def _list(self) -> dict[str, list[int]]:
        files = {}
        with open(self.path, "rb") as f:
            f.seek(-TABLE_SIZE, 2)
            while block := unmask(f.read(0x10000)):
                for at in range(0, len(block), ENTRY):
                    if block[at + 0xE8 : at + 0xF0] == bytes(8):
                        return files
                    flags, length = struct.unpack_from("<HH", block, at + 0xE4)
                    size, offset = struct.unpack_from("<qq", block, at + 0xF0)
                    name = norm(block[at : at + length].decode("latin1").rstrip("\0"))
                    if size > 0 and name.startswith("content\\cars\\") and name.endswith(KEEP):
                        files[name] = [flags, size, offset]
        return files

    def __contains__(self, path: str) -> bool:
        return norm(path) in self.files

    def read(self, path: str, start: int = 0, length: int | None = None) -> bytes:
        """`start` must be a multiple of 8, because the mask repeats every 8 bytes."""
        flags, size, offset = self.files[norm(path)]
        length = size - start if length is None else min(length, size - start)
        with open(self.path, "rb") as f:
            f.seek(offset + start)
            data = f.read(length)
        return unmask(data) if flags & MASKED else data


def write_file(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f"{path.name}.{os.getpid()}.partial")
    partial.write_bytes(data)
    partial.replace(path)


# --- Protobuf ---
def varint(data: bytes, pos: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value, pos
        shift += 7
        if shift > 63:
            raise ValueError("bad number")


class Message:
    """One protobuf message, fields by number."""

    def __init__(self, data: bytes) -> None:
        self.fields: dict[int, list[Any]] = {}
        pos = 0
        while pos < len(data):
            tag, pos = varint(data, pos)
            kind = tag & 7
            if kind == 0:
                value, pos = varint(data, pos)
            elif kind in (1, 2, 5):
                if kind == 2:
                    size, pos = varint(data, pos)
                else:
                    size = 8 if kind == 1 else 4
                value = data[pos : pos + size]
                pos += size
                if len(value) != size:
                    raise ValueError("message is cut short")
            else:
                raise ValueError("not a protobuf message")
            self.fields.setdefault(tag >> 3, []).append(value)

    def all(self, number: int) -> list[Any]:
        return self.fields.get(number, [])

    def raw(self, number: int) -> bytes:
        values = self.fields.get(number)
        return values[0] if values and isinstance(values[0], bytes) else b""

    def text(self, number: int) -> str:
        return self.raw(number).decode("utf-8", "replace")

    def int(self, number: int, default: int = 0) -> int:
        values = self.fields.get(number)
        return values[0] if values and not isinstance(values[0], bytes) else default

    def float(self, number: int, default: float = 0.0) -> float:
        value = self.raw(number)
        return struct.unpack("<f", value)[0] if len(value) == 4 else default

    def sub(self, number: int) -> Message:
        return Message(self.raw(number))

    def subs(self, number: int) -> list[Message]:
        return [Message(v) for v in self.all(number)]

    def vector(self, number: int, default: float = 0.0) -> tuple[float, float, float]:
        found = self.sub(number)
        return tuple(found.float(i, default) for i in (1, 2, 3))  # type: ignore[return-value]


def packed_ints(data: bytes) -> list[int]:
    out, pos, end = [], 0, len(data)
    while pos < end:
        byte = data[pos]
        pos += 1
        if byte < 0x80:
            out.append(byte)
            continue
        value, shift = byte & 0x7F, 7
        while True:
            byte = data[pos]
            pos += 1
            value |= (byte & 0x7F) << shift
            if byte < 0x80:
                break
            shift += 7
        out.append(value)
    return out


# --- Block-compressed pixels. Every decoder returns the 16 texels of a 4x4 block as RGBA tuples. ---
_PART2 = bytes.fromhex(
    "cccc8888eeeeecc8c880feecfec8ec80c800ffecfe80e800ffe8ff00fff0f000f710008e7100"
    "08ce008c731031008cce088c31106666366c17e80ff0718e399caaaaf0f05a5a33cc3c3c55aa"
    "9696a55a73ce13c8324c3bdc6996c33c99660660027204e44e402720c936936c39c6639c9336"
    "9cc6817ee718ccf00fcc7744ee22"
)
_PART3 = bytes.fromhex(
    "aa6850506a5a50405a5a42005450a0a8a5a50000a0a050505555a0a05a5a5050aa550000aa555500aaaa5500"
    "9090909094949494a4a4a4a4a9a594502a0a4250a59450400a425054a5a5a50055a0a0a0a8a854546a6a4040"
    "a4a450001a1a05000050a4a4aaa590901469691469691400a08585a0aa82141450a4a4506a5a0200a9a58000"
    "5090a0a8a8a090502424242400aa5500249249242449922450a50a50500aa550aaaa444466660000a5a0a5a0"
    "50a050a06928692844aaaa4466666600aa44444454a854a89580958096969600a85454a880959580aa141414"
    "96960000aaaa1414a05050a0a0a5a5a09600000040804080a9a8a9a8aaaaaa442a4a5254"
)
PART2 = [[int.from_bytes(_PART2[p * 2 : p * 2 + 2], "big") >> i & 1 for i in range(16)] for p in range(64)]
PART3 = [[int.from_bytes(_PART3[p * 4 : p * 4 + 4], "big") >> 2 * i & 3 for i in range(16)] for p in range(64)]
ANCHOR2 = [int(c, 16) for c in "fffffffffffffffff282288f28228822ff6828ff28222ff66268ff22fffff22f"]
ANCHOR3A = [int(c, 16) for c in "33ff83ff88666533338f336a588685ff8f356a8ff3f5ffff3f55585a5a8dfc33"]
ANCHOR3B = [int(c, 16) for c in "f883ff38fffffff8f8f3f8f83f6affa8f3faa89a6f8f3668f3ffffffffff3ff8"]
WEIGHTS = {
    2: (0, 21, 43, 64),
    3: (0, 9, 18, 27, 37, 46, 55, 64),
    4: (0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64),
}
# subsets, partition bits, rotation bits, index selector, colour bits, alpha bits, own p-bit, shared p-bit, index bits, second index bits
BC7_MODES = (
    (3, 4, 0, 0, 4, 0, 1, 0, 3, 0),
    (2, 6, 0, 0, 6, 0, 0, 1, 3, 0),
    (3, 6, 0, 0, 5, 0, 0, 0, 2, 0),
    (2, 6, 0, 0, 7, 0, 1, 0, 2, 0),
    (1, 0, 2, 1, 5, 6, 0, 0, 2, 3),
    (1, 0, 2, 0, 7, 8, 0, 0, 2, 2),
    (1, 0, 0, 0, 7, 7, 1, 0, 4, 0),
    (2, 6, 0, 0, 5, 5, 1, 0, 2, 0),
)
_WHOLE = [0] * 16


def bc7_block(block: bytes) -> list[tuple[int, int, int, int]]:
    bits = int.from_bytes(block, "little")
    low = bits & 0xFF
    if not low:
        return [(0, 0, 0, 0)] * 16
    mode = (low & -low).bit_length() - 1
    subsets, part_bits, rot_bits, sel_bits, cb, ab, own_p, shared_p, ib, ib2 = BC7_MODES[mode]
    bits >>= mode + 1
    part = bits & ((1 << part_bits) - 1)
    bits >>= part_bits
    rotation = bits & ((1 << rot_bits) - 1)
    bits >>= rot_bits
    selector = bits & ((1 << sel_bits) - 1)
    bits >>= sel_bits

    count = subsets * 2
    mask = (1 << cb) - 1
    ends = [[0, 0, 0, 255] for _ in range(count)]
    for channel in (0, 1, 2):
        for end in ends:
            end[channel] = bits & mask
            bits >>= cb
    if ab:
        mask = (1 << ab) - 1
        for end in ends:
            end[3] = bits & mask
            bits >>= ab
    if own_p or shared_p:
        for i, end in enumerate(ends):
            p = (bits >> (i if own_p else i >> 1)) & 1
            for channel in range(4 if ab else 3):
                end[channel] = end[channel] << 1 | p
        bits >>= count if own_p else subsets
        cb += 1
        ab += 1 if ab else 0
    for end in ends:
        for channel in (0, 1, 2):
            value = end[channel] << (8 - cb)
            end[channel] = value | value >> cb
        if ab:
            value = end[3] << (8 - ab)
            end[3] = value | value >> ab

    if subsets == 1:
        table, anchors = _WHOLE, (0,)
    elif subsets == 2:
        table, anchors = PART2[part], (0, ANCHOR2[part])
    else:
        table, anchors = PART3[part], (0, ANCHOR3A[part], ANCHOR3B[part])

    first = []
    for i in range(16):
        width = ib - 1 if i in anchors else ib
        first.append(bits & ((1 << width) - 1))
        bits >>= width
    if not ib2:
        palettes = []
        for s in range(subsets):
            (r0, g0, b0, a0), (r1, g1, b1, a1) = ends[s * 2], ends[s * 2 + 1]
            palettes.append(
                [
                    ((r0 * (64 - w) + r1 * w + 32) >> 6, (g0 * (64 - w) + g1 * w + 32) >> 6,
                     (b0 * (64 - w) + b1 * w + 32) >> 6, (a0 * (64 - w) + a1 * w + 32) >> 6)
                    for w in WEIGHTS[ib]
                ]
            )
        return [palettes[s][i] for s, i in zip(table, first)]

    second = []
    for i in range(16):
        width = ib2 - 1 if i == 0 else ib2
        second.append(bits & ((1 << width) - 1))
        bits >>= width
    (r0, g0, b0, a0), (r1, g1, b1, a1) = ends
    colour_i, alpha_i, colour_w, alpha_w = first, second, WEIGHTS[ib], WEIGHTS[ib2]
    if selector:
        colour_i, alpha_i, colour_w, alpha_w = alpha_i, colour_i, alpha_w, colour_w
    colours = [
        ((r0 * (64 - w) + r1 * w + 32) >> 6, (g0 * (64 - w) + g1 * w + 32) >> 6, (b0 * (64 - w) + b1 * w + 32) >> 6)
        for w in colour_w
    ]
    alphas = [(a0 * (64 - w) + a1 * w + 32) >> 6 for w in alpha_w]
    out = []
    for c, a in zip(colour_i, alpha_i):
        r, g, b = colours[c]
        alpha = alphas[a]
        if rotation == 1:
            r, alpha = alpha, r
        elif rotation == 2:
            g, alpha = alpha, g
        elif rotation == 3:
            b, alpha = alpha, b
        out.append((r, g, b, alpha))
    return out


def bc1_block(block: bytes, *, opaque: bool = False) -> list[tuple[int, int, int, int]]:
    c0, c1, indices = struct.unpack("<HHI", block)
    pal = []
    for c in (c0, c1):
        r, g, b = c >> 11, c >> 5 & 63, c & 31
        pal.append((r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2, 255))
    (r0, g0, b0, _), (r1, g1, b1, _) = pal
    if c0 > c1 or opaque:
        pal.append(((2 * r0 + r1) // 3, (2 * g0 + g1) // 3, (2 * b0 + b1) // 3, 255))
        pal.append(((r0 + 2 * r1) // 3, (g0 + 2 * g1) // 3, (b0 + 2 * b1) // 3, 255))
    else:
        pal.append(((r0 + r1) // 2, (g0 + g1) // 2, (b0 + b1) // 2, 255))
        pal.append((0, 0, 0, 0))
    return [pal[indices >> 2 * i & 3] for i in range(16)]


def _bc4_values(block: bytes) -> list[int]:
    a, b = block[0], block[1]
    if a > b:
        pal = [a, b, *((a * (7 - i) + b * i) // 7 for i in range(1, 7))]
    else:
        pal = [a, b, *((a * (5 - i) + b * i) // 5 for i in range(1, 5)), 0, 255]
    bits = int.from_bytes(block[2:], "little")
    return [pal[bits >> 3 * i & 7] for i in range(16)]


def bc3_block(block: bytes) -> list[tuple[int, int, int, int]]:
    return [(r, g, b, a) for (r, g, b, _), a in zip(bc1_block(block[8:], opaque=True), _bc4_values(block))]


def bc4_block(block: bytes) -> list[tuple[int, int, int, int]]:
    return [(v, v, v, 255) for v in _bc4_values(block)]


def bc5_block(block: bytes) -> list[tuple[int, int, int, int]]:
    return [(r, g, 255, 255) for r, g in zip(_bc4_values(block[:8]), _bc4_values(block[8:]))]


# ACE's PixelFormat number -> (bytes per block, decoder)
BLOCK_FORMATS = {
    12: (8, bc1_block), 13: (8, bc1_block), 16: (16, bc3_block), 17: (16, bc3_block),
    27: (8, bc4_block), 35: (16, bc5_block), 33: (16, bc7_block), 34: (16, bc7_block),
}
PLAIN_FORMATS = {1: 1, 2: 4, 3: 4, 5: 4, 6: 4}  # bytes per pixel; 5 and 6 are BGRA


class Image:
    """RGBA pixels, 4 bytes each, rows from the top."""

    def __init__(self, width: int, height: int, data: bytes | bytearray) -> None:
        self.width, self.height, self.data = width, height, data

    def at(self, u: float, v: float) -> tuple[int, int, int, int]:
        """Nearest pixel; texture coordinates repeat."""
        x = int(u % 1.0 * self.width) % self.width
        y = int(v % 1.0 * self.height) % self.height
        p = (y * self.width + x) * 4
        return tuple(self.data[p : p + 4])  # type: ignore[return-value]

    def average(self) -> tuple[float, float, float]:
        """The mean colour as linear light, roughly."""
        count = self.width * self.height
        return tuple((sum(self.data[c::4]) / count / 255.0) ** 2.2 for c in range(3))  # type: ignore[return-value]


class Texture:
    """What a `.texture` file says about the pixels beside it."""

    def __init__(self, data: bytes) -> None:
        info = Message(data)
        self.width, self.height = info.int(1), info.int(2)
        self.mips = max(1, info.int(3, 1))
        self.format = info.int(4)
        tiling = info.sub(12)
        self.tile_w, self.tile_h = tiling.int(1), tiling.int(2)
        self.offsets = packed_ints(tiling.raw(4))
        if not 0 < self.width <= 16384 or not 0 < self.height <= 16384:
            raise ValueError("bad texture size")
        if self.format not in BLOCK_FORMATS and self.format not in PLAIN_FORMATS:
            raise ValueError(f"texture format {self.format} is not supported")

    def mip_for(self, size: int) -> int:
        """The smallest mip that is still at least `size` wide."""
        mip = 0
        while mip + 1 < self.mips and self.width >> (mip + 1) >= size and self.height >> (mip + 1) >= 4:
            mip += 1
        return mip

    def decode(self, read: Any, mip: int = 0, crop: tuple[int, int, int, int] | None = None) -> Image:
        """`read(start, length)` returns bytes of the `.texturemips`. `crop` is x, y, width, height, in steps of 4."""
        width, height = max(1, self.width >> mip), max(1, self.height >> mip)
        x0, y0, w, h = crop or (0, 0, width, height)
        if x0 < 0 or y0 < 0 or w <= 0 or h <= 0 or x0 + w > width or y0 + h > height or (x0 | y0) & 3:
            raise ValueError("crop is outside the picture")
        if self.format in PLAIN_FORMATS:
            return self._plain(read, mip, width, x0, y0, w, h)
        size, decoder = BLOCK_FORMATS[self.format]
        out = bytearray(w * h * 4)
        tiles: dict[int, bytes] = {}
        known: dict[bytes, list[tuple[int, int, int, int]]] = {}
        tiled = bool(self.tile_w and self.offsets)
        across = -(-width // self.tile_w) if tiled else 1
        if tiled:
            if mip >= len(self.offsets):
                raise ValueError("no such mip")
            first, pitch = self.offsets[mip] * TILE, self.tile_w // 4 * size
        else:
            first, pitch = sum(self._linear(m) for m in range(mip)), -(-width // 4) * size
        for by in range(y0, y0 + h, 4):
            for bx in range(x0, x0 + w, 4):
                if tiled:
                    tile = by // self.tile_h * across + bx // self.tile_w
                    at = by % self.tile_h // 4 * pitch + bx % self.tile_w // 4 * size
                else:
                    tile, at = 0, by // 4 * pitch + bx // 4 * size
                data = tiles.get(tile)
                if data is None:
                    data = tiles[tile] = read(first + tile * TILE, TILE if tiled else self._linear(mip))
                block = data[at : at + size]
                if len(block) != size:
                    raise ValueError("texture is cut short")
                pixels = known.get(block)
                if pixels is None:
                    pixels = known[block] = decoder(block)
                cols = min(4, x0 + w - bx)
                for row in range(min(4, y0 + h - by)):
                    p = ((by - y0 + row) * w + bx - x0) * 4
                    for col in range(cols):
                        out[p : p + 4] = pixels[row * 4 + col]
                        p += 4
        return Image(w, h, out)

    def _linear(self, mip: int) -> int:
        width, height = max(1, self.width >> mip), max(1, self.height >> mip)
        if self.format in PLAIN_FORMATS:
            return width * height * PLAIN_FORMATS[self.format]
        return -(-width // 4) * -(-height // 4) * BLOCK_FORMATS[self.format][0]

    def _plain(self, read: Any, mip: int, width: int, x0: int, y0: int, w: int, h: int) -> Image:
        if self.tile_w and self.offsets:
            raise ValueError("tiled plain textures are not supported")
        step = PLAIN_FORMATS[self.format]
        data = read(sum(self._linear(m) for m in range(mip)), self._linear(mip))
        if len(data) != self._linear(mip):
            raise ValueError("texture is cut short")
        out = bytearray()
        for y in range(y0, y0 + h):
            row = data[(y * width + x0) * step : (y * width + x0 + w) * step]
            if step == 1:
                row = b"".join(bytes((v, v, v, 255)) for v in row)
            elif self.format in (5, 6):
                swapped = bytearray(row)
                swapped[0::4], swapped[2::4] = row[2::4], row[0::4]
                row = bytes(swapped)
            out += row
        return Image(w, h, out)


def load_texture(archive: Archive, path: str, size: int = 0, crop: tuple[int, int, int, int] | None = None) -> Image:
    """Decode a texture by the path of its `.texture` file, at the smallest mip that is at least `size` wide."""
    info = Texture(archive.read(path))
    pixels = path[: -len(".texture")] + ".texturemips"
    return info.decode(lambda start, length: archive.read(pixels, start, length), info.mip_for(size) if size else 0, crop)


def png(image: Image, *, alpha: bool = False) -> bytes:
    """A PNG file; each row stored as the difference to the row above, which suits smooth pictures."""
    w, h, data = image.width, image.height, bytes(image.data)
    step = 4 if alpha else 3
    if not alpha:
        rgb = bytearray(w * h * 3)
        for c in range(3):
            rgb[c::3] = data[c::4]
        data = bytes(rgb)
    stride = w * step
    above = bytes(stride)
    rows = []
    for y in range(h):
        row = data[y * stride : (y + 1) * stride]
        rows.append(b"\2" + bytes([(a - b) & 255 for a, b in zip(row, above)]))
        above = row

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    head = struct.pack(">IIBBBBB", w, h, 8, 6 if alpha else 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b"")
