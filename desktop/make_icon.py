"""Create the application icon as a PNG and a Windows ICO."""

import math
import struct
import zlib
from pathlib import Path


def rgb(x, y):
    center = (x - 0.5, y - 0.5)
    radius = math.hypot(*center)
    if radius > 0.478:
        return (0, 0, 0, 0)
    if 0.426 < radius < 0.442:
        return (199, 164, 105, 255)

    columns = 0.345 < y < 0.666 and any(
        abs(x - column) < 0.026 for column in (0.349, 0.5, 0.651)
    )
    roof = (
        0.24 < x < 0.76 and
        0.221 + abs(x - 0.5) * 0.47 < y < 0.353
    )
    steps = ((0.28 < x < 0.72 and 0.652 < y < 0.705) or
             (0.24 < x < 0.76 and 0.722 < y < 0.758))
    if columns or roof or steps:
        return (235, 212, 164, 255)
    return (28, 54, 45, 255)


def png(size):
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            samples = [
                rgb((x + dx) / size, (y + dy) / size)
                for dy in (0.25, 0.75) for dx in (0.25, 0.75)
            ]
            opaque = [pixel for pixel in samples if pixel[3]]
            colors = [sum(pixel[c] for pixel in opaque) // len(opaque) for c in range(3)] if opaque else [0, 0, 0]
            rows.extend([*colors, len(opaque) * 255 // 4])

    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows, 9))
        + chunk(b"IEND", b"")
    )


def main():
    icons = Path(__file__).parent / "src-tauri" / "icons"
    icons.mkdir(parents=True, exist_ok=True)
    sizes = (16, 32, 48, 64, 128, 256)
    entries = bytearray(struct.pack("<HHH", 0, 1, len(sizes)))
    contents = bytearray()
    for size in sizes:
        picture = png(size)
        offset = 6 + 16 * len(sizes) + len(contents)
        entries.extend(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(picture), offset))
        contents.extend(picture)
    (icons / "icon.png").write_bytes(picture)
    (icons / "icon.ico").write_bytes(entries + contents)


if __name__ == "__main__":
    main()
