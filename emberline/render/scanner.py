"""The scanner: a shallow arc showing the whole ring, centred on the camera.

Each lantern powers its own stretch. Where one is out, the arc is dark and shows only a dim
ring where the lantern stands. In a full blackout embers show too.
"""

import numpy as np

from ..sim.entities import Mood
from ..sim.game import RIFTS, Game, sector
from ..sim.terrain import HIGHEST, LOWEST
from ..sim.world import CEILING, WORLD_W, delta, wrap
from .palette import COURIER, EMBER, LANTERN, NEEDLER, RIFT, SIPHON, UNDERTOW
from .shapes import Shape, ShapeBatch

CELLS = 100
MIDDLE_Y = 470.0
HALF_H = 42.0
SAG = 26.0  # how far the ends hang below the middle
UNLIT = (*(c * 0.45 for c in LANTERN[:3]), 1.0)


def visible(game: Game, x: float) -> bool:
    return game.reveal > 0 or game.lanterns[int(sector(x))].lit


def _place(offset, y, half_w: float):
    """Map a distance from the camera and a height in the sea onto the arc."""
    u = np.asarray(offset) / (WORLD_W / 2)
    level = (np.asarray(y) - LOWEST) / (CEILING - LOWEST) * 2 - 1
    return np.stack((u * half_w, MIDDLE_Y - SAG * u * u + level * (HALF_H - 8)), -1)


def draw_scanner(
    game: Game, batch: ShapeBatch, camera: float, alpha: float, view_w: float, calm: bool = False
) -> None:
    half_w = max(180.0, min(620.0, view_w - 300))  # leaves the corners for score and wave
    offset = ((np.arange(CELLS) + 0.5) / CELLS - 0.5) * WORLD_W
    world_x = wrap(camera + offset)
    index = sector(world_x).astype(int)
    lit = np.array([lamp.lit or game.reveal > 0 for lamp in game.lanterns])[index]
    alarm = np.array([lamp.drained for lamp in game.lanterns])[index]
    if not calm and int(game.time * 5) % 2:
        alarm[:] = False  # blink

    color = np.empty((CELLS, 4), np.float32)
    color[:] = (0.006, 0.030, 0.042, 0.85)
    color[~lit] = (0.002, 0.002, 0.004, 0.75)
    color[alarm] = (0.16, 0.045, 0.008, 0.9)
    u = offset / (WORLD_W / 2)
    cells = np.stack((u * half_w, MIDDLE_Y - SAG * u * u), 1)
    batch.add(Shape.PANEL, cells, (half_w / CELLS - 0.7, HALF_H), color, n=CELLS)

    # Seabed outline, only where there is light to see it by.
    shown = offset[lit]
    if len(shown):
        beds = game.terrain.heights[
            (world_x[lit] / WORLD_W * len(game.terrain.heights)).astype(int)
        ]
        dots = _place(shown, beds, half_w)
        batch.add(Shape.ORB, dots, (1.5, 1.5), (0.03, 0.16, 0.16, 1), n=len(shown))

    def blip(thing, color, size: float, glow: float = 5.0, always: bool = False) -> None:
        if always or visible(game, thing.x):
            spot = _place(float(delta(camera, thing.x)), thing.y, half_w)
            batch.add(Shape.ORB, spot, (size, size), color, glow=glow)

    for x in RIFTS:
        if visible(game, x):
            spot = _place(float(delta(camera, x)), (LOWEST + HIGHEST) / 2, half_w)
            batch.add(Shape.ORB, spot, (3, 3), RIFT, glow=6.0)
    for lantern in game.lanterns:
        if lantern.lit:
            blip(lantern, LANTERN, 3.2)
        else:  # shows why the stretch is dark, and where to take an ember
            spot = _place(float(delta(camera, lantern.x)), lantern.y, half_w)
            batch.add(Shape.RING, spot, (6.0, 6.0), UNLIT)
    for siphon in game.siphons:
        fleeing = siphon.mood is Mood.FLEE
        pulse = 4.5 + 1.5 * np.sin(game.time * 16) if fleeing else 3.0
        blip(
            siphon,
            EMBER if fleeing else SIPHON,
            pulse,
            9.0 if fleeing else 5.0,
            fleeing and game.blackout,
        )
    for foe in game.foes:
        blip(foe, NEEDLER, 1.6 if foe.school else 3.4, 4.0)
    if game.undertow:
        blip(game.undertow, UNDERTOW, 6.0, 8.0)
    for ember in game.embers:
        if not ember.carried:
            blip(ember, EMBER, 2.6, 8.0, game.blackout)

    # The courier, and brackets around the part of the ring on screen.
    pose, _ = game.interpolated(alpha)
    spot = _place(float(delta(camera, pose.x)), pose.y, half_w)
    batch.add(Shape.ORB, spot, (3.6, 3.6), (1, 1, 1, 1), glow=7.0)
    edge = view_w / (WORLD_W / 2) * half_w
    for x in (-edge, edge):
        batch.add(Shape.BEAM, (x, MIDDLE_Y), (HALF_H, 1.2), COURIER, np.pi / 2, 3.0)
