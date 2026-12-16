"""
List or copy files out of one of ACE's .kspkg archives. Only reads the archive.

    python tools/ace_files.py list    "<game>/content.kspkg" mx5 compatiblepart
    python tools/ace_files.py extract "<game>/content.kspkg" out_folder ks_mazda_mx5_na/presets

Every word after the archive (or the output folder) must appear in the file's path.
Keep the output outside this project: the files belong to Kunos.
"""

from pathlib import Path
import struct
import sys

KEY = (0x9F9721A97D1135C1).to_bytes(8, "little")
TABLE_SIZE = 0x4000000
ENTRY = 256


def unmask(data: bytes) -> bytes:
    size = len(data)
    if not size:
        return data
    pad = (KEY * (size // 8 + 1))[:size]
    return (int.from_bytes(data, "little") ^ int.from_bytes(pad, "little")).to_bytes(size, "little")


def entries(archive: Path):
    """(path, flags, size, offset) for each file in the archive."""
    with open(archive, "rb") as f:
        f.seek(-TABLE_SIZE, 2)
        blocks = []
        while True:
            block = unmask(f.read(0x10000))
            blocks.append(block)
            if not block or any(block[i + 0xE8 : i + 0xF0] == bytes(8) for i in range(0, len(block), ENTRY)):
                break
    table = b"".join(blocks)
    for at in range(0, len(table), ENTRY):
        if table[at + 0xE8 : at + 0xF0] == bytes(8):
            break
        flags, length = struct.unpack_from("<HH", table, at + 0xE4)
        _hash, size, offset = struct.unpack_from("<Qqq", table, at + 0xE8)
        yield table[at : at + length].decode("latin1").rstrip("\0"), flags, size, offset


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[0] not in ("list", "extract") or (argv[0] == "extract" and len(argv) < 4):
        print(__doc__)
        return 1
    archive = Path(argv[1])
    out = Path(argv[2]).resolve() if argv[0] == "extract" else None
    words = [w.lower().replace("/", "\\") for w in argv[3 if out else 2 :]]
    count = 0
    for name, flags, size, offset in entries(archive):
        path = name.replace("/", "\\")
        if size <= 0 or not all(w in path.lower() for w in words):
            continue
        count += 1
        if out is None:
            print(f"{size:>14,}  {path}")
            continue
        target = (out / path.replace("\\", "/")).resolve()
        if not target.is_relative_to(out):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(archive, "rb") as f:
            f.seek(offset)
            data = f.read(size)
        target.write_bytes(unmask(data) if flags & 0x100 else data)
    print(f"{count} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
