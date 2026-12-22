"""The things that move around the ring besides the courier."""

from dataclasses import dataclass
from enum import Enum, auto


@dataclass(slots=True)
class Mover:
    x: float
    y: float
    old_x: float = 0.0  # position at the previous step, for smooth drawing
    old_y: float = 0.0

    def __post_init__(self):
        self.remember()

    def remember(self) -> None:
        self.old_x, self.old_y = self.x, self.y


@dataclass(slots=True)
class Beam(Mover):
    """`x` is the leading tip."""

    direction: int = 1
    speed: float = 0.0
    travelled: float = 0.0


class Mood(Enum):
    ROAM = auto()  # looking for, or heading to, a lit lantern
    DRAIN = auto()  # latched on and drinking
    FLEE = auto()  # full, carrying an ember to the nearest rift


@dataclass(slots=True)
class Siphon(Mover):
    mood: Mood = Mood.ROAM
    target: int | None = None  # lantern index
    vx: float = 0.0
    vy: float = 0.0
    phase: float = 0.0
    aim: float = 0.0  # seconds until it can spit again


@dataclass(slots=True)
class Barb(Mover):
    vx: float = 0.0
    vy: float = 0.0
    life: float = 0.0


@dataclass(slots=True)
class Ember(Mover):
    vy: float = 0.0
    life: float = 0.0  # seconds left before it burns out
    carried: bool = False


@dataclass(slots=True)
class Lantern:
    x: float
    y: float
    light: float = 1.0
    lit: bool = True
    drained: bool = False  # a siphon is drinking from it now


class Event(Enum):
    """What happened in a step, for effects now and sound later."""

    FIRE = auto()
    KILL = auto()
    STOLEN = auto()  # a siphon has taken an ember
    CAUGHT = auto()
    RELIT = auto()
    LOST = auto()  # an ember went down a rift or burned out
    SPIT = auto()
    HIT = auto()  # the courier was destroyed
    RESPAWN = auto()
    EXTRA_LIFE = auto()
    BLACKOUT = auto()
    WAVE_HELD = auto()
    FOE_DOWN = auto()
    CUT = auto()  # a thread was cut
    SWALLOW = auto()  # a bellmaw ate a beam
    UNDERTOW = auto()
    FLARE = auto()
    SLIP = auto()
    OVERHEAT = auto()
