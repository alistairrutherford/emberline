"""Particles. The CPU only decides where each one starts; the GPU works out the rest.

Each particle's path is a formula of its age, so nothing has to be updated per frame and a lost
GPU device costs nothing: the starting values are simply sent again.
"""

import numpy as np

from ..sim.clock import STEP
from ..sim.entities import Event, Mood
from ..sim.game import RIFTS, Game
from .palette import BARB, COURIER, EMBER, LANTERN, NEEDLER, RIFT, SIPHON, UNDERTOW, WEAVER

CAPACITY = 32768

# Must match `Particle` in shaders/particles.wgsl.
PARTICLE = np.dtype(
    [
        ("pos", "<f4", 2),  # position on the ring
        ("vel", "<f4", 2),
        ("color", "<f4", 4),  # linear RGB and brightness
        ("birth", "<f4"),
        ("life", "<f4"),  # 0 marks an unused slot
        ("size", "<f4"),
        ("drag", "<f4"),
    ]
)

BURSTS = {  # event: (colour, count, speed, life, size)
    Event.KILL: (SIPHON, 220, 620, 0.8, 4.0),
    Event.STOLEN: (EMBER, 90, 260, 0.8, 4.0),
    Event.CAUGHT: (EMBER, 90, 380, 0.5, 4.0),
    Event.RELIT: (LANTERN, 420, 760, 1.4, 5.0),
    Event.LOST: (RIFT, 260, 420, 1.3, 4.5),
    Event.HIT: (COURIER, 700, 980, 1.6, 5.0),
    Event.RESPAWN: (LANTERN, 200, 480, 0.8, 4.0),
    Event.FOE_DOWN: (NEEDLER, 180, 620, 0.8, 4.0),
    Event.CUT: (WEAVER, 70, 340, 0.5, 3.5),
    Event.SWALLOW: (BARB, 40, 170, 0.4, 3.5),
    Event.UNDERTOW: (UNDERTOW, 200, 420, 1.2, 4.0),
    Event.SLIP: (LANTERN, 200, 700, 0.8, 4.0),
    Event.OVERHEAT: (EMBER, 260, 360, 1.6, 4.5),
    Event.EXTRA_LIFE: (COURIER, 200, 420, 1.2, 4.0),
}


class Sparks:
    def __init__(self, amount: float = 1.0):
        self.amount = amount  # scales the size of bursts
        self.data = np.zeros(CAPACITY, PARTICLE)
        self.total = 0  # particles ever added; the renderer uses it to send only new ones
        self.rng = np.random.default_rng(0)

    def add(self, time: float, pos, vel, color, life, size, drag: float, n: int) -> None:
        slots = (self.total + np.arange(n)) % CAPACITY  # the oldest are overwritten first
        new = np.zeros(n, PARTICLE)
        new["pos"], new["vel"], new["color"] = pos, vel, color
        new["birth"], new["life"], new["size"], new["drag"] = time, life, size, drag
        self.data[slots] = new
        self.total += n

    def burst(self, time: float, x: float, y: float, color, n, speed, life, size) -> None:
        rng = self.rng
        n = max(int(n * self.amount), 1)
        angle = rng.uniform(0, 2 * np.pi, n)
        push = speed * rng.uniform(0.05, 1.0, n) ** 0.7
        vel = np.stack((np.cos(angle) * push, np.sin(angle) * push), 1)
        lives, sizes = life * rng.uniform(0.35, 1.0, n), size * rng.uniform(0.4, 1.0, n)
        self.add(time, (x, y), vel, color, lives, sizes, 2.6, n)

    def step(self, game: Game) -> None:
        time = game.time
        for event, x, y in game.events:
            if event in BURSTS:
                self.burst(time, x, y, *BURSTS[event])
        self._wake(game, time)
        for ember in game.embers:
            self._drift(time, ember.x, ember.y, EMBER, 1, 6, (0, 30), 0.9)
        for siphon in game.siphons:
            if siphon.mood is Mood.FLEE:
                self._drift(time, siphon.x, siphon.y, EMBER, 1, 10, (0, 0), 0.7)
            elif siphon.mood is Mood.DRAIN and game.tick % 2:
                lamp = game.lanterns[siphon.target]
                self._drift(time, lamp.x, lamp.y + 20, LANTERN, 1, 16, (0, 120), 0.7)
        if game.tick % 4 == 0:
            for x in RIFTS:
                self._drift(time, x, game.terrain.height(x), RIFT, 1, 50, (0, 70), 2.2)

    def _wake(self, game: Game, time: float) -> None:
        p = game.player
        if p.thrust <= 0.1:
            return
        n = 24 if game.dash > 0 else 5
        r = self.rng.uniform(-1, 1, (n, 4))
        moved = game.pose.x - game.previous.x if abs(game.pose.x - game.previous.x) < 999 else 0
        x = p.x - p.facing * 28 - moved * np.abs(r[:, 2])
        vel = np.stack((p.vx * 0.25 - p.facing * 260 + r[:, 3] * 60, r[:, 1] * 70), 1)
        life = 0.3 + 0.45 * np.abs(r[:, 3])
        self.add(time, np.stack((x, p.y + r[:, 0] * 7), 1), vel, EMBER, life, 4.0, 1.5, n)

    def _drift(self, time, x, y, color, n, spread, vel, life) -> None:
        r = self.rng.uniform(-1, 1, (n, 4))
        at = np.stack((x + r[:, 0] * spread, y + r[:, 1] * spread * 0.4), 1)
        push = np.stack((vel[0] + r[:, 2] * 22, vel[1] * (1 + 0.5 * r[:, 3])), 1)
        self.add(time - STEP, at, push, color, life, 3.2, 0.5, n)
