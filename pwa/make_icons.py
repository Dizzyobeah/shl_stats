"""Regenerate icon-192.png / icon-512.png (stdlib only): dark tile, white puck with a red stripe."""
import struct
import zlib


def png(n: int, path: str) -> None:
    c, r = n / 2, n * 0.30
    rows = []
    for y in range(n):
        row = bytearray([0])
        for x in range(n):
            dx, dy = x - c, y - c
            in_puck = dx * dx + dy * dy <= r * r
            stripe = abs(dy) <= r * 0.18
            row += bytes((200, 16, 46) if in_puck and stripe else (255, 255, 255) if in_puck else (14, 17, 23))
        rows.append(bytes(row))
    def chunk(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0)) \
        + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b"")
    open(path, "wb").write(data)


for size in (192, 512):
    png(size, f"icon-{size}.png")
