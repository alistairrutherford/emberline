"""Draws the app icon with the game's own renderer: a lantern in dark water."""

import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

import numpy as np

from emberline.render.offscreen import render_image
from emberline.render.palette import EMBER, LANTERN, hot
from emberline.render.renderer import request_device
from emberline.render.shapes import Shape, ShapeBatch

SIZE = 1024


def draw() -> np.ndarray:
    batch = ShapeBatch(64)
    batch.add(Shape.PANEL, (0, 0), (600, 600), (0.004, 0.018, 0.034, 1))
    batch.add(Shape.RING, (0, 60), (372, 372), (0.03, 0.12, 0.13, 1), glow=60)
    batch.add(Shape.LANTERN, (0, 20), (215, 300), LANTERN, 0.05, 170)
    for x, y, size in ((-250, 180, 9), (260, 90, 12), (190, -210, 8), (-200, -120, 10)):
        batch.add(Shape.ORB, (x, y), (size, size), hot(EMBER, 2), glow=34)
    image = render_image(request_device(), batch, SIZE, SIZE, 0.4, bloom=1.0).copy()
    # A rounded square with the margin that Mac icons use.
    axis = np.abs(np.arange(SIZE) + 0.5 - SIZE / 2)
    corner = np.maximum(np.stack(np.meshgrid(axis, axis)) - (412 - 185), 0)
    edge = 185 - np.hypot(*corner)
    image[..., 3] = (np.clip(edge + 0.5, 0, 1) * 255).astype(np.uint8)
    return image


def png(image: np.ndarray) -> bytes:
    def chunk(tag: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))

    rows = b"".join(b"\0" + row.tobytes() for row in image)
    header = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)
    parts = chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")
    return b"\x89PNG\r\n\x1a\n" + parts


def main(target: Path) -> None:
    with tempfile.TemporaryDirectory() as folder:
        full = Path(folder) / "full.png"
        full.write_bytes(png(draw()))
        icons = Path(folder) / "icon.iconset"
        icons.mkdir()
        for size in (16, 32, 128, 256, 512):
            for scale, suffix in ((1, ""), (2, "@2x")):
                pixels = str(size * scale)
                out = icons / f"icon_{size}x{size}{suffix}.png"
                command = ["sips", "-z", pixels, pixels, str(full), "--out", str(out)]
                subprocess.run(command, check=True, capture_output=True)
        subprocess.run(["iconutil", "-c", "icns", str(icons), "-o", str(target)], check=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
