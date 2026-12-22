"""Tuning values for the game. Distances in units, times in seconds."""

from typing import NamedTuple

# Beams
BEAM_SPEED = 4600.0  # added to the courier's own speed
BEAM_LENGTH = 260.0
BEAM_RANGE = 1300.0  # about the view ahead, so nothing is hit off screen
BEAM_REACH_Y = 52.0  # generous half height of the hit test
FIRE_INTERVAL = 0.11
MAX_BEAMS = 6

# Siphons
SIPHON_RADIUS = 38.0
SPAWN_DISTANCE = 1700.0  # at least this far from the courier, so always off screen
ROAM_SPEED = 170.0
FLEE_SPEED = 290.0
FLEE_HEIGHT = -60.0
STEERING = 2.5  # per second
DRAIN_TIME = 8.0
LATCH_HEIGHT = 96.0  # above the lantern

# Lanterns and embers
REGROW_TIME = 25.0
EMBER_SINK = 150.0
EMBER_LIFE = 14.0
CATCH_DISTANCE = 80.0
RELIGHT_DISTANCE = 100.0

# Lives
LIVES = 3
EXTRA_LIFE_EVERY = 15_000  # points
CONTACT_DISTANCE = 54.0  # between a courier and a siphon
COURIER_RADIUS = 20.0  # added to a creature's own radius
RESPAWN_TIME = 1.5
SHIELD_TIME = 2.5

# Barbs, which roaming siphons spit at a nearby courier
BARBS_FROM = 2  # first wave with barbs
BARB_SPEED = 430.0
BARB_LIFE = 3.0
BARB_RADIUS = 26.0
BARB_SIGHT = 950.0
BARB_INTERVAL = 2.8
MAX_BARBS = 14

# Creatures
NEEDLER_LEAD = 640.0
NEEDLER_SPEED = 2300.0
NEEDLER_AIM = 0.6  # visible warning before it shoots
NEEDLER_INTERVAL = 2.6
NEEDLE_SPEED = 620.0  # relative to the courier
WEAVER_SPEED = 270.0
THREAD_LIFE = 10.0
THREADS_EACH = 4
THREAD_RADIUS = 20.0
BELLMAW_SPEED = 95.0
BELLMAW_HEALTH = 3
INHALE_TIME = 2.2
EXHALE_TIME = 1.9
SHOAL_SIZE = 10
SHOAL_SPEED = 900.0
SHOAL_TRAIL = 400.0
SCATTER_TIME = 1.2
LUNGE_TIME = 1.1
UNDERTOW_FROM = 2  # first wave it can appear
STALL_SPEED = 250.0
STALL_TIME = 7.0
ESCAPE_SPEED = 900.0
ESCAPE_TIME = 1.5
UNDERTOW_START = 800.0  # how far behind the courier it appears
UNDERTOW_SPEED = 130.0
UNDERTOW_REACH = 900.0
UNDERTOW_PULL = 1500.0
UNDERTOW_LIFT = 260.0
UNDERTOW_RADIUS = 58.0

# Flare
FLARES = 3
FLARE_REACH = 1000.0  # either side of the camera, just past the screen edge
REVEAL_TIME = 5.0  # the whole scanner stays lit

# Slipstream
SLIP_DISTANCE = 3840.0  # a quarter of the ring
SLIP_TIME = 0.45
SLIP_SHIELD = 0.35  # a moment of safety on arrival
SLIP_HEAT = 0.6
COOL_RATE = 0.1  # per second
STALLED_TIME = 2.0  # engine out after overheating

# Score
KILL_POINTS = 100
SAVE_POINTS = 175  # killed while draining a lantern
CARRIER_POINTS = 225
CATCH_POINTS = 100
RELIGHT_POINTS = 250
LANTERN_BONUS = 100  # per lit lantern, times the wave number up to 5

# Waves
REST_TIME = 4.0
HOARD_DELAY = 3.0  # in a blackout, how long until a siphon carries an ember out again


class Wave(NamedTuple):
    count: int  # siphons in the whole wave
    at_once: int
    interval: float  # seconds between arrivals
    pace: float  # multiplies swimming and draining speed


class Difficulty(NamedTuple):
    lives: int
    pace: float  # multiplies creature speed
    interval: float  # multiplies the time between arrivals
    crowd: int  # added to how many siphons come at once


DIFFICULTIES = {
    "gentle": Difficulty(5, 0.8, 1.3, -1),
    "standard": Difficulty(LIVES, 1.0, 1.0, 0),
    "fierce": Difficulty(3, 1.2, 0.8, 1),
}


def wave_plan(number: int, difficulty: str = "standard") -> Wave:
    level = DIFFICULTIES[difficulty]
    step = number - 1
    return Wave(
        count=min(10 + 3 * step, 34),
        at_once=min(4 + step // 2, 9) + level.crowd,
        interval=max(4.0 - 0.3 * step, 1.6) * level.interval,
        pace=min(1.0 + 0.06 * step, 1.6) * level.pace,
    )
