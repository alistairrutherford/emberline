"""A small stroke font, drawn with the same glowing lines as the beams."""

from functools import lru_cache
from itertools import pairwise
from math import atan2, hypot

import numpy as np

from .shapes import Shape, ShapeBatch

# Each glyph is strokes separated by "|"; each stroke is points as xy digits on a 4 x 6 grid.
GLYPHS = {
    "A": "00 03 26 43 40|02 42",
    "B": "00 06 36 45 44 33 03|33 42 41 30 00",
    "C": "45 36 16 05 01 10 30 41",
    "D": "00 06 26 44 42 20 00",
    "E": "46 06 00 40|03 33",
    "F": "46 06 00|03 33",
    "G": "45 36 16 05 01 10 30 41 43 23",
    "H": "00 06|40 46|03 43",
    "I": "16 36|26 20|10 30",
    "J": "46 41 30 10 01",
    "K": "00 06|46 03 40",
    "L": "06 00 40",
    "M": "00 06 23 46 40",
    "N": "00 06 40 46",
    "O": "10 01 05 16 36 45 41 30 10",
    "P": "00 06 36 45 44 33 03",
    "Q": "10 01 05 16 36 45 41 30 10|22 40",
    "R": "00 06 36 45 44 33 03|23 40",
    "S": "45 36 16 05 04 13 33 42 41 30 10 01",
    "T": "06 46|26 20",
    "U": "06 01 10 30 41 46",
    "V": "06 20 46",
    "W": "06 10 23 30 46",
    "X": "00 46|06 40",
    "Y": "06 23 46|23 20",
    "Z": "06 46 00 40",
    "0": "10 01 05 16 36 45 41 30 10|12 34",
    "1": "15 26 20|10 30",
    "2": "05 16 36 45 44 00 40",
    "3": "06 46 24 33 42 41 30 10 01",
    "4": "30 36 02 42",
    "5": "46 06 03 33 42 41 30 00",
    "6": "36 16 04 01 10 30 41 42 33 03",
    "7": "06 46 10",
    "8": "13 04 05 16 36 45 44 33 13 02 01 10 30 41 42 33",
    "9": "10 30 42 45 36 16 05 04 13 43",
    "-": "13 33",
    "+": "13 33|24 22",
    ".": "20 20",
    "/": "00 46",
    ":": "21 21|24 24",
    "%": "00 46|05 05|41 41",
    "?": "05 16 36 45 44 23 22|20 20",
    " ": "",
}
ADVANCE = 5.8  # grid units per character


@lru_cache(maxsize=256)
def _strokes(text: str) -> np.ndarray:
    """Rows of (middle x, middle y, half length, angle) in grid units."""
    rows = []
    for column, letter in enumerate(text):
        for stroke in filter(None, GLYPHS.get(letter, GLYPHS["?"]).split("|")):
            points = [(int(p[0]) + column * ADVANCE, int(p[1])) for p in stroke.split()]
            for (ax, ay), (bx, by) in pairwise(points):
                length = hypot(bx - ax, by - ay)
                rows.append(((ax + bx) / 2, (ay + by) / 2, length / 2, atan2(by - ay, bx - ax)))
    return np.array(rows, np.float64).reshape(-1, 4)


def text_width(text: str, scale: float) -> float:
    return max(len(text) * ADVANCE - (ADVANCE - 4), 0) * scale


def draw_text(
    batch: ShapeBatch, text: str, x: float, y: float, scale: float, color, align: float = 0.0
) -> None:
    """Draw with the baseline at y. `align` is 0 for left, 0.5 for centre, 1 for right."""
    rows = _strokes(text.upper())
    n = len(rows)
    if not n:
        return
    left = x - text_width(text, scale) * align
    weight = max(scale * 0.26, 0.9)
    at = np.stack((left + rows[:, 0] * scale, y + rows[:, 1] * scale), 1)
    size = np.stack((rows[:, 2] * scale + weight, np.full(n, weight)), 1)
    batch.add(Shape.BEAM, at, size, color, rows[:, 3], scale * 1.6, n=n)
