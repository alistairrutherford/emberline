"""CPU side of the instanced shapes. Must match `Instance` in shaders/shapes.wgsl."""

from enum import IntEnum

import numpy as np


class Shape(IntEnum):
    ORB = 0
    BEAM = 1
    RING = 2
    COURIER = 3
    LANTERN = 4
    SIPHON = 5
    PANEL = 6
    NEEDLER = 7
    WEAVER = 8
    BELLMAW = 9
    FISH = 10
    UNDERTOW = 11


INSTANCE = np.dtype(
    [
        ("pos", "<f4", 2),
        ("size", "<f4", 2),  # half extents in world units
        ("rot", "<f4"),
        ("kind", "<u4"),
        ("glow", "<f4"),  # halo radius in world units
        ("level", "<f4"),  # per-shape amount 0..1, such as a lantern's light
        ("color", "<f4", 4),  # linear RGB and opacity
    ]
)


class ShapeBatch:
    """Preallocated instances, refilled each frame."""

    def __init__(self, capacity: int = 4096):
        self.data = np.zeros(capacity, INSTANCE)
        self.count = 0
        self.hud_start: int | None = None  # shapes from here on are drawn over the bloom

    def clear(self) -> None:
        self.count = 0
        self.hud_start = None

    def add(self, kind, pos, size, color, rot=0.0, glow=0.0, level=1.0, n: int = 1) -> None:
        """Append n instances. Each value may be shared or given per instance."""
        end = self.count + n
        if end > len(self.data):
            raise ValueError(f"shape batch is full ({len(self.data)} instances)")
        out = self.data[self.count : end]
        out["kind"], out["pos"], out["size"], out["color"] = kind, pos, size, color
        out["rot"], out["glow"], out["level"] = rot, glow, level
        self.count = end

    def fit(self, start: int, view_w: float, needed: float = 800.0) -> None:
        """Shrink everything added since `start` if the window is too narrow to hold it."""
        scale = min(view_w / needed, 1.0)
        if scale < 1:
            for name in ("pos", "size", "glow"):
                self.data[name][start : self.count] *= scale

    @property
    def active(self) -> np.ndarray:
        return self.data[: self.count]
