"""Seabed heights. The same samples drive collision and the GPU, so they cannot disagree."""

import numpy as np

from .world import WORLD_W

SAMPLES = 2048
SPACING = WORLD_W / SAMPLES
LOWEST, HIGHEST = -480.0, -300.0


class Terrain:
    def __init__(self, seed: int = 1):
        rng = np.random.default_rng(seed)
        # Whole numbers of waves per lap make the seabed join up at the seam.
        waves = np.arange(3, 60)
        amplitude = rng.uniform(0.3, 1.0, len(waves)) / waves
        phase = rng.uniform(0, 2 * np.pi, len(waves))
        angle = np.linspace(0, 2 * np.pi, SAMPLES, endpoint=False)[:, None]
        raw = (amplitude * np.sin(angle * waves + phase)).sum(axis=1)
        raw = (raw - raw.min()) / (raw.max() - raw.min())
        self.heights = (LOWEST + raw * (HIGHEST - LOWEST)).astype(np.float32)

    def height(self, x: float) -> float:
        position = x / SPACING
        index = int(position // 1)
        fraction = position - index
        a = float(self.heights[index % SAMPLES])
        b = float(self.heights[(index + 1) % SAMPLES])
        return a + (b - a) * fraction
