"""Turns the game state into shape instances, positioned relative to the camera."""

from math import cos, pi, sin
from typing import NamedTuple

import numpy as np

from ..sim import rules
from ..sim.entities import Mood
from ..sim.game import RIFTS, Game, between
from ..sim.world import delta
from .creatures import draw_creatures, draw_flash
from .hud import draw_hud
from .markers import draw_markers
from .palette import BARB, COURIER, EMBER, LANTERN, RIFT, SIPHON, hot
from .scanner import draw_scanner
from .shapes import Shape, ShapeBatch

MAX_LIGHTS = 8  # must match shaders/sea.wgsl


class View(NamedTuple):
    """What the renderer needs besides the shapes."""

    camera: float = 0.0  # position on the ring
    darkness: float = 0.0
    lights: np.ndarray = np.zeros((MAX_LIGHTS, 4), np.float32)  # x, y, radius, strength

    def brightness(self, x: float, y: float) -> float:
        """How visible something at a camera-relative position is during a blackout."""
        away = ((self.lights[:, 0] - x) ** 2 + (self.lights[:, 1] - y) ** 2) ** 0.5
        reach = np.maximum(self.lights[:, 2], 1.0)
        glow = float((self.lights[:, 3] * np.exp(-((away / reach) ** 2))).sum())
        return 1 - self.darkness * (1 - min(glow, 1.0))


DAYLIGHT = View()


class Style(NamedTuple):
    """How the player wants things shown."""

    calm: bool = False  # nothing blinks
    markers: bool = False
    hints: bool = False
    hud: bool = True


PLAIN = Style()


def _dim(color, amount: float):
    return (*color[:3], color[3] * amount)


def draw_game(
    game: Game, batch: ShapeBatch, alpha: float, view_w: float = 960.0, style: Style = PLAIN
) -> View:
    """Fill the batch and return the camera and lighting.

    `view_w` is half the visible width in world units.
    """
    pose, camera = game.interpolated(alpha)
    batch.clear()

    def place(mover) -> tuple[float, float]:
        x, y = between(mover, alpha)
        return float(delta(camera, x)), y

    view = View(camera, game.darkness * (1 - game.flash), _lights(game, pose, camera, place))
    _draw_rifts(game, batch, view)
    _draw_lanterns(game, batch, view)
    for siphon in game.siphons:
        _draw_siphon(game, batch, siphon, place(siphon), view)
    draw_creatures(game, batch, view, place)

    for beam in game.beams:
        x, y = place(beam)
        half = min(beam.travelled, rules.BEAM_LENGTH) / 2
        batch.add(
            Shape.BEAM, (x - beam.direction * half, y), (half, 3), hot(LANTERN, 2.4), glow=16.0
        )

    for barb in game.barbs:  # always visible, even in a blackout
        heading = float(np.arctan2(barb.vy, barb.vx))
        batch.add(Shape.BEAM, place(barb), (15, 4.5), hot(BARB, 1.6), heading, 18.0)

    if game.flying:
        _draw_courier(game, batch, camera, pose, style.calm)

    for ember in game.embers:
        dying = not ember.carried and ember.life < 4
        if dying and not style.calm and int(game.time * 8) % 2:
            continue
        size = 10 + 1.5 * sin(game.time * 9)
        if dying and style.calm:  # shrink steadily instead of blinking
            size *= 0.4 + 0.15 * ember.life
        batch.add(Shape.ORB, place(ember), (size, size), hot(EMBER, 2.2), glow=46.0)

    draw_flash(game, batch, style.calm)
    if style.markers:
        draw_markers(game, batch, view, place)
    batch.hud_start = batch.count
    if style.hud:
        draw_scanner(game, batch, camera, alpha, view_w, style.calm)
        draw_hud(game, batch, view_w, style.hints)
    return view


def _lights(game: Game, pose, camera: float, place) -> np.ndarray:
    lights = []
    if game.flying:
        engine = 230 + 130 * game.player.thrust
        lights.append((float(delta(camera, pose.x)), pose.y, engine, 0.9))
    lights += [(*place(ember), 280, 0.9) for ember in game.embers[:2]]
    lights += [
        (x - beam.direction * rules.BEAM_LENGTH / 2, y, 300, 0.8)
        for beam in game.beams
        for x, y in [place(beam)]
    ]
    out = np.zeros((MAX_LIGHTS, 4), np.float32)
    if lights:
        out[: len(lights)] = lights[:MAX_LIGHTS]
    return out


def _draw_rifts(game: Game, batch: ShapeBatch, view: View) -> None:
    for x in RIFTS:
        near = float(delta(view.camera, x))
        color = _dim(RIFT, 0.7 * view.brightness(near, game.terrain.height(x)))
        for i in range(-3, 4):
            height = (62 - 13 * abs(i)) * (0.8 + 0.2 * sin(game.time * 2.3 + i * 1.9))
            at = x + i * 17
            floor = game.terrain.height(at)
            spot = (float(delta(view.camera, at)), floor + height * 0.6)
            batch.add(Shape.BEAM, spot, (height, 2.5), color, pi / 2, 30.0)


def _draw_lanterns(game: Game, batch: ShapeBatch, view: View) -> None:
    lamps = game.lanterns
    x = np.array([lamp.x for lamp in lamps])
    at = np.stack((delta(view.camera, x), [lamp.y for lamp in lamps]), 1)
    light = np.array([lamp.light if lamp.lit else 0.0 for lamp in lamps])
    sway = np.sin(game.time * 0.6 + x) * 0.08
    color = np.array([_dim(LANTERN, view.brightness(*spot)) for spot in at], np.float32)
    batch.add(Shape.LANTERN, at, (56, 80), color, sway, 70.0, light, len(lamps))
    if game.carried:  # show where the ember can go
        ring = 70 + 12 * sin(game.time * 6)
        for lamp, spot in zip(lamps, at):
            if not lamp.lit:
                batch.add(Shape.RING, spot, (ring, ring), (*EMBER[:3], 0.8), glow=14.0)


def _draw_siphon(
    game: Game, batch: ShapeBatch, siphon, at: tuple[float, float], view: View
) -> None:
    fill = 0.0
    spin = 1.2
    if siphon.mood is Mood.DRAIN:
        lantern = game.lanterns[siphon.target]
        fill, spin = 1 - lantern.light, 4.0
        gap = at[1] - lantern.y
        width = 3 + 1.5 * sin(game.time * 20)
        middle = (at[0], at[1] - gap / 2)
        batch.add(Shape.BEAM, middle, (gap / 2, width), LANTERN, pi / 2, 14.0)
    elif siphon.mood is Mood.FLEE:
        fill, spin = 1.0, 6.0
    size = 38 + 10 * fill
    rot = game.time * spin + siphon.phase
    seen = _dim(SIPHON, max(view.brightness(*at), 0.04))
    batch.add(Shape.SIPHON, at, (size, size), seen, rot, 26.0)
    if fill > 0:
        core = 4 + 8 * fill
        batch.add(Shape.ORB, at, (core, core), EMBER, glow=20 + 30 * fill)


def _draw_courier(game: Game, batch: ShapeBatch, camera: float, pose, calm: bool) -> None:
    side = 1 if pose.turn >= 0 else -1
    heading = pose.pitch if side > 0 else pi - pose.pitch
    squash = max(abs(pose.turn), 0.35)  # narrows edge-on while turning
    at = (float(delta(camera, pose.x)), pose.y)
    batch.add(Shape.COURIER, at, (46 * squash, 32), COURIER, heading, 24.0)
    if game.shield > 0.6 or (game.shield > 0 and calm) or int(game.shield * 12) % 2:
        batch.add(Shape.RING, at, (66, 66), _dim(LANTERN, 0.7), glow=16.0)
    if game.player.thrust > 0:
        tail = (at[0] - cos(heading) * 26, at[1] - sin(heading) * 26)
        flicker = 0.85 + 0.15 * sin(game.time * 70)
        flame = (150 if game.dash > 0 else 26) * game.player.thrust * flicker
        batch.add(Shape.BEAM, tail, (flame, 5), EMBER, heading, 20.0)
