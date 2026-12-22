"""Draws the creatures, their threads, the undertow and the flare."""

from __future__ import annotations

from math import atan2, hypot, pi, sin
from typing import TYPE_CHECKING

import numpy as np

from ..sim.foes import Kind
from ..sim.game import Game
from ..sim.world import delta
from .palette import BARB, BELLMAW, LANTERN, NEEDLER, SHOAL, UNDERTOW, WEAVER, hot
from .shapes import Shape, ShapeBatch

if TYPE_CHECKING:
    from .view import View

FAINTEST = 0.05  # creatures never vanish completely in a blackout


def draw_creatures(game: Game, batch: ShapeBatch, view: View, place) -> None:
    def seen(color, at, least: float = FAINTEST):
        return (*color[:3], color[3] * max(view.brightness(*at), least))

    if game.undertow:
        tow = game.undertow
        at = place(tow)
        size = 60 + 200 * tow.power
        color = (*UNDERTOW[:3], 0.75 * tow.power)
        batch.add(Shape.UNDERTOW, at, (size, size), color, glow=30.0)

    for thread in game.threads:
        at = (float(delta(view.camera, thread.x)) + thread.dx / 2, thread.y + thread.dy / 2)
        half = hypot(thread.dx, thread.dy) / 2
        fade = min(thread.life, 1.0) * (0.8 + 0.2 * sin(game.time * 9 + thread.x))
        color = seen((*WEAVER[:3], fade), at, 0.25)
        batch.add(Shape.BEAM, at, (half, 2), color, atan2(thread.dy, thread.dx), 12.0)

    fish = [f for f in game.foes if f.kind is Kind.SHOAL]
    if fish:
        at = np.array([place(f) for f in fish])
        color = np.array([seen(SHOAL, spot) for spot in at], np.float32)
        heading = np.arctan2([f.vy for f in fish], [f.vx for f in fish])
        batch.add(Shape.FISH, at, (20, 12), color, heading, 12.0, n=len(fish))

    for foe in game.foes:
        if foe.kind is Kind.SHOAL:
            continue
        at = place(foe)
        if foe.kind is Kind.NEEDLER:
            aim = 0.0 if delta(foe.x, game.player.x) > 0 else pi
            batch.add(Shape.NEEDLER, at, (44, 24), seen(NEEDLER, at), aim, 22.0)
            if foe.charge > 0:  # warning before it shoots
                size = 3 + 8 * foe.charge
                batch.add(Shape.ORB, at, (size, size), BARB, glow=30 * foe.charge)
        elif foe.kind is Kind.WEAVER:
            batch.add(Shape.WEAVER, at, (34, 34), seen(WEAVER, at), game.time * 1.6, 22.0)
            if foe.anchor:  # the thread being drawn out, harmless until fixed
                ax, ay = float(delta(view.camera, foe.anchor[0])), foe.anchor[1]
                dx, dy = at[0] - ax, at[1] - ay
                middle = (ax + dx / 2, ay + dy / 2)
                faint = seen((*WEAVER[:3], 0.25), middle)
                if hypot(dx, dy) < 900:
                    half = hypot(dx, dy) / 2 + 1
                    batch.add(Shape.BEAM, middle, (half, 1), faint, atan2(dy, dx))
        else:
            size = 66 + 6 * foe.charge
            # Darker while breathing out, so the soft centre stands out against it.
            color = seen(hot(BELLMAW, 0.12 + 0.68 * foe.charge), at)
            batch.add(Shape.BELLMAW, at, (size, size), color, 0.0, 26.0, foe.charge)
            if not foe.inhaling:  # its soft centre shows it can be hurt
                core = 8 + 4 * foe.health
                batch.add(Shape.ORB, at, (core, core), hot(BARB, 1.5), glow=34.0)


def draw_flash(game: Game, batch: ShapeBatch, calm: bool) -> None:
    """One wave of light rolling outwards, which avoids a harsh full-screen flash."""
    if game.flash <= 0:
        return
    at = (-game.camera.offset, game.player.y)
    size = 60 + 1500 * (1 - game.flash)
    batch.add(
        Shape.RING, at, (size, size), (*LANTERN[:3], game.flash * (0.3 if calm else 1)), glow=220.0
    )
