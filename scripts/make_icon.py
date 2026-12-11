"""Draw the integration icon (an original blue tile with a simple train front) as a PNG, standard library only."""

import struct
import sys
import zlib

SIZE = 256
BLUE = (0, 99, 211)
WHITE = (255, 255, 255)
DARK = (0, 60, 130)


def inside_rounded(x, y, x0, y0, x1, y1, r):
    if not (x0 <= x < x1 and y0 <= y < y1):
        return False
    cx = min(max(x, x0 + r), x1 - r - 1)
    cy = min(max(y, y0 + r), y1 - r - 1)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def pixel(x, y):
    if not inside_rounded(x, y, 0, 0, SIZE, SIZE, 48):
        return (0, 0, 0, 0)
    colour = BLUE
    if inside_rounded(x, y, 56, 40, 200, 176, 28):  # train body
        colour = WHITE
        if inside_rounded(x, y, 74, 58, 182, 112, 10):  # windscreen
            colour = DARK
        if inside_rounded(x, y, 76, 134, 100, 154, 10) or inside_rounded(x, y, 156, 134, 180, 154, 10):  # lights
            colour = BLUE
    if y in range(196, 206) and 40 <= x < 216:  # rails
        colour = WHITE
    if y in range(214, 222) and 40 <= x < 216 and (x // 16) % 2 == 0:  # sleepers
        colour = WHITE
    return (*colour, 255)


def png(path):
    rows = b"".join(b"\x00" + b"".join(bytes(pixel(x, y)) for x in range(SIZE)) for y in range(SIZE))

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)
    with open(path, "wb") as file:
        file.write(
            b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b"")
        )


if __name__ == "__main__":
    png(sys.argv[1])
