"""Render without a window, for tests and screenshots."""

import struct
import zlib
from pathlib import Path

import numpy as np
import wgpu

from .renderer import Renderer
from .shapes import ShapeBatch
from .sparks import Sparks
from .view import DAYLIGHT, View

FORMAT = "rgba8unorm-srgb"


def render_image(
    device: wgpu.GPUDevice,
    batch: ShapeBatch,
    width: int,
    height: int,
    time: float = 0.0,
    view: View = DAYLIGHT,
    heights: np.ndarray | None = None,
    sparks: Sparks | None = None,
    bloom: float = 0.0,
) -> np.ndarray:
    texture = device.create_texture(
        size=(width, height, 1),
        format=FORMAT,
        usage=wgpu.TextureUsage.RENDER_ATTACHMENT | wgpu.TextureUsage.COPY_SRC,
    )
    renderer = Renderer(device, FORMAT, heights, len(batch.data), bloom)
    renderer.draw(texture, batch, time, view, sparks)
    pixels = device.queue.read_texture(
        {"texture": texture},
        {"bytes_per_row": width * 4, "rows_per_image": height},
        (width, height, 1),
    )
    return np.frombuffer(pixels, np.uint8).reshape(height, width, 4)


def save_png(path: Path, image: np.ndarray) -> None:
    def chunk(tag: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))

    height, width = image.shape[:2]
    rows = b"".join(b"\0" + row.tobytes() for row in image[..., :3])
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )
