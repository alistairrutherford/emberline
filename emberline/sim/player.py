"""The courier's flight model."""

from dataclasses import dataclass
from math import exp

from .clock import STEP
from .terrain import Terrain
from .world import CEILING, wrap


@dataclass(frozen=True)
class Controls:
    """Each axis is -1..1. Horizontal input both turns the courier and thrusts."""

    x: float = 0.0
    y: float = 0.0
    fire: bool = False
    flare: bool = False
    slip: bool = False


@dataclass(frozen=True)
class Flight:
    """Tuning values. Top speed is thrust / drag."""

    thrust: float = 2500.0  # units/s^2
    drag: float = 1.35  # per second; low enough to coast
    climb_speed: float = 760.0  # units/s
    climb_response: float = 13.0  # per second; higher is snappier
    clearance: float = 34.0  # gap kept above the seabed

    @property
    def top_speed(self) -> float:
        return self.thrust / self.drag


class Player:
    def __init__(self, terrain: Terrain, x: float = 400.0, tuning: Flight | None = None):
        self.terrain = terrain
        self.tuning = tuning or Flight()
        self.x, self.y = wrap(x), 0.0
        self.vx = self.vy = 0.0
        self.facing = 1
        self.thrust = 0.0  # 0..1, for the wake and later the engine sound

    def step(self, controls: Controls) -> None:
        tune = self.tuning
        if controls.x:
            self.facing = 1 if controls.x > 0 else -1
        self.thrust = min(abs(controls.x), 1.0)

        # Exact solution of thrust against drag, so speed never overshoots.
        target = self.facing * self.thrust * tune.top_speed
        self.vx = target + (self.vx - target) * exp(-tune.drag * STEP)
        climb = max(-1.0, min(1.0, controls.y)) * tune.climb_speed
        self.vy = climb + (self.vy - climb) * exp(-tune.climb_response * STEP)

        self.x = wrap(self.x + self.vx * STEP)
        self.y += self.vy * STEP
        self.stay_in_water()

    def slipstream(self, speed: float) -> None:
        """One step of a dash, which ignores thrust and drag."""
        self.thrust = 1.0
        self.vy = 0.0
        self.x = wrap(self.x + self.facing * speed * STEP)
        self.vx = self.facing * self.tuning.top_speed  # speed on leaving the dash
        self.stay_in_water()

    def stay_in_water(self) -> None:
        # Probe nose, middle and tail so slopes push the craft up before it clips them.
        floor = max(self.terrain.height(self.x + dx) for dx in (-40.0, 0.0, 40.0))
        floor += self.tuning.clearance
        if self.y < floor:
            self.y, self.vy = floor, max(self.vy, 0.0)
        elif self.y > CEILING:
            self.y, self.vy = CEILING, min(self.vy, 0.0)
