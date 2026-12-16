"""
EifelRP — a small QR code maker, so the pairing code never leaves this PC.

Byte mode, error correction M, versions 1 to 6 (up to 106 characters), after ISO/IEC 18004.
"""

from __future__ import annotations

from collections.abc import Callable

# version: (data bytes, error correction bytes per block, blocks)
VERSIONS = {1: (16, 10, 1), 2: (28, 16, 1), 3: (44, 26, 1), 4: (64, 18, 2), 5: (86, 24, 2), 6: (108, 16, 4)}

MASKS: list[Callable[[int, int], bool]] = [
    lambda r, c: (r + c) % 2 == 0,
    lambda r, c: r % 2 == 0,
    lambda r, c: c % 3 == 0,
    lambda r, c: (r + c) % 3 == 0,
    lambda r, c: (r // 2 + c // 3) % 2 == 0,
    lambda r, c: r * c % 2 + r * c % 3 == 0,
    lambda r, c: (r * c % 2 + r * c % 3) % 2 == 0,
    lambda r, c: ((r + c) % 2 + r * c % 3) % 2 == 0,
]

_EXP = [1] * 255
for _i in range(1, 255):
    _EXP[_i] = _EXP[_i - 1] << 1 ^ (0x11D if _EXP[_i - 1] & 0x80 else 0)
_LOG = {value: power for power, value in enumerate(_EXP)}


def _times(a: int, b: int) -> int:
    return _EXP[(_LOG[a] + _LOG[b]) % 255] if a and b else 0


def _error_correction(data: bytes, count: int) -> bytes:
    generator = [1]
    for power in range(count):
        generator = [
            (generator[i] if i < len(generator) else 0) ^ (_times(generator[i - 1], _EXP[power]) if i else 0)
            for i in range(len(generator) + 1)
        ]
    rest = list(data) + [0] * count
    for i in range(len(data)):
        factor = rest[i]
        for j, g in enumerate(generator):
            rest[i + j] ^= _times(g, factor)
    return bytes(rest[-count:])


def _codewords(text: bytes, version: int) -> bytes:
    size, ec_size, blocks = VERSIONS[version]
    bits = f"0100{len(text):08b}" + "".join(f"{b:08b}" for b in text)
    bits += "0" * min(4, size * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    data = bytes(int(bits[i : i + 8], 2) for i in range(0, len(bits), 8))
    data += bytes([0xEC, 0x11] * size)[: size - len(data)]
    per_block = size // blocks
    parts = [data[i * per_block : (i + 1) * per_block] for i in range(blocks)]
    checks = [_error_correction(p, ec_size) for p in parts]
    return bytes(p[i] for i in range(per_block) for p in parts) + bytes(c[i] for i in range(ec_size) for c in checks)


def _format_bits(mask: int) -> int:
    rest = mask << 10  # level M is 00
    for shift in range(14, 9, -1):
        if rest >> shift & 1:
            rest ^= 0x537 << (shift - 10)
    return (mask << 10 | rest) ^ 0x5412


def _penalty(grid: list[list[int]]) -> int:
    n = len(grid)
    score = 0
    for line in [*grid, *(list(col) for col in zip(*grid))]:
        run = 1
        for i in range(1, n + 1):
            if i < n and line[i] == line[i - 1]:
                run += 1
                continue
            score += run - 2 if run >= 5 else 0
            run = 1
        text = "".join(map(str, line))
        for i in range(n - 10):
            score += 40 if text[i : i + 11] in ("10111010000", "00001011101") else 0
    for r in range(n - 1):
        for c in range(n - 1):
            score += 3 if grid[r][c] == grid[r][c + 1] == grid[r + 1][c] == grid[r + 1][c + 1] else 0
    dark = sum(map(sum, grid))
    return score + 10 * int(abs(dark * 20 / (n * n) - 10))


def make_qr(text: str) -> list[str]:
    """The code as rows of "1" (dark) and "0", without the white border it needs around it."""
    raw = text.encode("utf-8")
    version = next((v for v, spec in VERSIONS.items() if len(raw) + 2 <= spec[0]), None)
    if version is None:
        raise ValueError("Too long for this QR code.")
    n = 17 + 4 * version
    grid = [[0] * n for _ in range(n)]
    fixed = [[False] * n for _ in range(n)]

    def put(r: int, c: int, dark: bool) -> None:
        if 0 <= r < n and 0 <= c < n:
            grid[r][c] = int(dark)
            fixed[r][c] = True

    for i in range(n):
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for top, left in ((0, 0), (0, n - 7), (n - 7, 0)):
        for r in range(-1, 8):
            for c in range(-1, 8):
                ring = max(abs(r - 3), abs(c - 3))
                put(top + r, left + c, ring in (0, 1, 3))
    if version > 1:
        for r in range(-2, 3):
            for c in range(-2, 3):
                put(n - 7 + r, n - 7 + c, max(abs(r), abs(c)) != 1)

    def put_format(mask: int) -> None:
        bits = _format_bits(mask)
        for i in range(15):
            dark = bool(bits >> i & 1)
            put(i if i < 6 else i + 1 if i < 8 else n - 15 + i, 8, dark)
            put(8, n - 1 - i if i < 8 else 7 if i == 8 else 14 - i, dark)
        put(n - 8, 8, True)

    put_format(0)
    bits = "".join(f"{b:08b}" for b in _codewords(raw, version))
    places = []
    upward = True
    for right in [*range(n - 1, 6, -2), 5, 3, 1]:
        for r in range(n - 1, -1, -1) if upward else range(n):
            places += [(r, c) for c in (right, right - 1) if not fixed[r][c]]
        upward = not upward
    for i, (r, c) in enumerate(places):
        grid[r][c] = int(bits[i]) if i < len(bits) else 0

    def masked(mask: int) -> list[list[int]]:
        put_format(mask)
        out = [row[:] for row in grid]
        for r, c in places:
            out[r][c] ^= MASKS[mask](r, c)
        return out

    best = min((masked(m) for m in range(8)), key=_penalty)
    return ["".join(map(str, row)) for row in best]
