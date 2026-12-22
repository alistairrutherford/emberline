"""The creatures that come for the courier rather than the lanterns.

Each asks for a different answer:
- Needler: holds station ahead of you and shoots where you are going. Change speed or reverse.
- Weaver: strings harmful threads around lanterns. Cut them with a beam, or kill the weaver.
- Bellmaw: swallows shots while inhaling and spits them back. Wait for it to breathe out.
- Shoal: scatters from beams and regroups behind you. Turn on it when it gathers.
- Undertow: comes if you linger, and drags you in. It cannot be shot; outrun it.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from math import cos, exp, hypot, pi, sin, sqrt
from typing import TYPE_CHECKING

from . import rules
from .clock import STEP
from .entities import Barb, Event, Mover
from .world import CEILING, delta, wrap

if TYPE_CHECKING:
    from .game import Game


class Kind(Enum):
    NEEDLER = auto()
    WEAVER = auto()
    BELLMAW = auto()
    SHOAL = auto()


RADIUS = {Kind.NEEDLER: 30.0, Kind.WEAVER: 34.0, Kind.BELLMAW: 62.0, Kind.SHOAL: 13.0}
POINTS = {Kind.NEEDLER: 200, Kind.WEAVER: 175, Kind.BELLMAW: 350, Kind.SHOAL: 30}


@dataclass(slots=True, eq=False)
class School:
    """The moving centre that one shoal gathers around."""

    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0
    scatter: float = 0.0  # 1 just after a beam passes, easing to 0
    timer: float = 4.0  # counts down to a lunge, then up through it


@dataclass(slots=True, eq=False)
class Foe(Mover):
    kind: Kind = Kind.NEEDLER
    vx: float = 0.0
    vy: float = 0.0
    phase: float = 0.0
    timer: float = 2.0
    health: int = 1
    charge: float = 0.0  # 0..1: needler aiming, or how wide a bellmaw is open
    inhaling: bool = True
    swallowed: int = 0
    slot: int = 0  # place within the shoal
    school: School | None = None
    anchor: tuple[float, float] | None = None  # where a weaver's next thread starts
    goal: tuple[float, float] | None = None

    @property
    def radius(self) -> float:
        return RADIUS[self.kind]


@dataclass(slots=True, eq=False)
class Thread:
    x: float
    y: float
    dx: float  # vector to the other end
    dy: float
    owner: Foe
    life: float = rules.THREAD_LIFE

    def distance(self, x: float, y: float) -> float:
        px, py = delta(self.x, x), y - self.y
        along = (px * self.dx + py * self.dy) / max(self.dx**2 + self.dy**2, 1e-6)
        along = max(0.0, min(1.0, along))
        return hypot(px - self.dx * along, py - self.dy * along)

    def crosses(self, tip: float, direction: int, swept: float, y: float) -> bool:
        """Whether a level beam, reaching `swept` back from its tip, cuts this thread."""
        if not self.dy or not 0 <= (y - self.y) / self.dy <= 1:
            return False
        at = self.x + self.dx * (y - self.y) / self.dy
        return -swept <= delta(tip, at) * direction <= 0


@dataclass(slots=True, eq=False)
class Undertow(Mover):
    power: float = 0.0  # grows to 1 as it arrives and shrinks as it leaves
    leaving: bool = False


def arrive(game: Game, kind: Kind) -> None:
    """Bring in one creature, or one whole shoal, off screen."""
    rng = game.rng
    x = wrap(game.player.x + rules.SPAWN_DISTANCE * float(rng.choice((-1, 1))))
    y = float(rng.uniform(0, 250))
    phase = float(rng.uniform(0, 2 * pi))
    if kind is Kind.SHOAL:
        school = School(x, y)
        for i in range(rules.SHOAL_SIZE):
            ox, oy = 18 * sqrt(i) * cos(i * 2.4), 18 * sqrt(i) * sin(i * 2.4)
            game.foes.append(Foe(wrap(x + ox), y + oy, kind=kind, slot=i, school=school))
        return
    health = rules.BELLMAW_HEALTH if kind is Kind.BELLMAW else 1
    game.foes.append(Foe(x, y, kind=kind, phase=phase, health=health))


def step_foes(game: Game) -> None:
    for school in {id(f.school): f.school for f in game.foes if f.school}.values():
        _step_school(game, school)
    for foe in game.foes:
        STEPS[foe.kind](game, foe)
    for thread in list(game.threads):
        thread.life -= STEP
        if thread.life <= 0:
            game.threads.remove(thread)


def _ease(rate: float) -> float:
    return 1 - exp(-rate * STEP)


def _limit(value: float, size: float) -> float:
    return max(-size, min(size, value))


def _move(game: Game, foe: Foe) -> None:
    foe.x = wrap(foe.x + foe.vx * STEP)
    floor = game.terrain.height(foe.x) + foe.radius + 12
    foe.y = max(floor, min(CEILING, foe.y + foe.vy * STEP))


def _step_needler(game: Game, foe: Foe) -> None:
    p = game.player
    gap = delta(foe.x, p.x)
    if game.flying:
        lead = delta(foe.x, p.x + p.facing * rules.NEEDLER_LEAD)
        want_x = _limit(p.vx + lead * 1.6, rules.NEEDLER_SPEED)
        goal = p.y + 150 * sin(game.time * 1.1 + foe.phase)
        if abs(gap) < 380:  # swing wide when passing, instead of ramming
            goal = p.y + (200 if foe.y >= p.y else -200)
        want_y = _limit((goal - foe.y) * 2.5, 420)
    else:
        want_x, want_y = 0.0, 0.0
    foe.vx += (want_x - foe.vx) * _ease(1.8)
    foe.vy += (want_y - foe.vy) * _ease(4.0)
    _move(game, foe)

    in_sight = game.flying and 250 < abs(gap) < 1000
    if foe.timer > rules.NEEDLER_AIM or in_sight:
        foe.timer -= STEP
    foe.charge = max(0.0, 1 - foe.timer / rules.NEEDLER_AIM)
    if foe.timer <= 0:
        foe.timer = rules.NEEDLER_INTERVAL
        # Aimed to meet the courier if it holds its course; any change of speed dodges it.
        dy = p.y - foe.y
        flight = max(hypot(gap, dy) / rules.NEEDLE_SPEED, 0.1)
        game.spit(foe, p.vx + gap / flight, p.vy * 0.3 + dy / flight)


def _step_weaver(game: Game, foe: Foe) -> None:
    if foe.goal is None:
        foe.goal = _choose_anchor(game, foe)
    dx, dy = delta(foe.x, foe.goal[0]), foe.goal[1] - foe.y
    away = hypot(dx, dy)
    if away < 14:
        if foe.anchor:
            ax, ay = foe.anchor
            tx, ty = delta(ax, foe.goal[0]), foe.goal[1] - ay
            mine = [t for t in game.threads if t.owner is foe]
            if hypot(tx, ty) < 900:
                if len(mine) >= rules.THREADS_EACH:
                    game.threads.remove(mine[0])
                game.threads.append(Thread(ax, ay, tx, ty, foe))
        foe.anchor, foe.goal = foe.goal, None
        return
    speed = min(rules.WEAVER_SPEED * game.plan.pace, away * 6)
    foe.vx, foe.vy = dx / away * speed, dy / away * speed
    foe.x = wrap(foe.x + foe.vx * STEP)
    foe.y += foe.vy * STEP


def _choose_anchor(game: Game, foe: Foe) -> tuple[float, float]:
    """A point near a lantern, preferring one that a siphon is already draining."""
    lamps = [lamp for lamp in game.lanterns if lamp.drained]
    lamps = lamps or [lamp for lamp in game.lanterns if lamp.lit]
    centre = min((lamp.x for lamp in lamps), key=lambda x: abs(delta(foe.x, x)), default=foe.x)
    x, y = centre, 0.0
    for _ in range(6):
        x = wrap(centre + float(game.rng.uniform(-380, 380)))
        y = max(float(game.rng.uniform(-200, 260)), game.terrain.height(x) + 70)
        if hypot(delta(foe.x, x), y - foe.y) > 280:
            break
    return x, y


def _step_bellmaw(game: Game, foe: Foe) -> None:
    p = game.player
    gap, rise = delta(foe.x, p.x), p.y - foe.y
    away = max(hypot(gap, rise), 1.0)
    speed = rules.BELLMAW_SPEED * game.plan.pace if game.flying else 0.0
    foe.vx += (gap / away * speed - foe.vx) * _ease(1.5)
    foe.vy += (rise / away * speed - foe.vy) * _ease(1.5)
    _move(game, foe)

    foe.charge += (float(foe.inhaling) - foe.charge) * _ease(7.0)
    foe.timer -= STEP
    if foe.timer > 0:
        return
    foe.inhaling = not foe.inhaling
    foe.timer = rules.INHALE_TIME if foe.inhaling else rules.EXHALE_TIME
    if not foe.inhaling:
        n = min(2 + foe.swallowed, 6)
        foe.swallowed = 0
        if game.flying and away < rules.BARB_SIGHT:
            for i in range(n):
                turn = (i - (n - 1) / 2) * 0.24
                ux, uy = gap / away, rise / away
                vx, vy = ux * cos(turn) - uy * sin(turn), ux * sin(turn) + uy * cos(turn)
                game.spit(foe, vx * rules.BARB_SPEED * 0.8, vy * rules.BARB_SPEED * 0.8)


def _step_school(game: Game, school: School) -> None:
    p = game.player
    school.scatter = max(0.0, school.scatter - STEP / rules.SCATTER_TIME)
    for beam in game.beams:
        ahead = delta(beam.x, school.x) * beam.direction
        if -rules.BEAM_LENGTH < ahead < 420 and abs(beam.y - school.y) < 130:
            school.scatter = 1.0
    school.timer -= STEP
    if school.timer < -rules.LUNGE_TIME:
        school.timer = 4.0
    lunging = school.timer < 0 and not school.scatter
    trail = 0.0 if lunging else p.facing * -rules.SHOAL_TRAIL
    dx, dy = delta(school.x, p.x + trail), p.y - school.y
    if not game.flying:
        dx = dy = 0.0
    school.vx += (_limit(dx * 2, rules.SHOAL_SPEED) - school.vx) * _ease(2.0)
    school.vy += (_limit(dy * 2, 380) - school.vy) * _ease(2.5)
    school.x = wrap(school.x + school.vx * STEP)
    school.y += school.vy * STEP


def _step_fish(game: Game, foe: Foe) -> None:
    school = foe.school
    angle = foe.slot * 2.4 + game.time * 1.4
    spread = 24 * sqrt(foe.slot + 0.5) * (1 + 2.6 * school.scatter)
    dx = delta(foe.x, school.x) + cos(angle) * spread
    dy = school.y + sin(angle) * spread - foe.y
    foe.vx += (school.vx + dx * 5 - foe.vx) * _ease(7.0)
    foe.vy += (school.vy + dy * 5 - foe.vy) * _ease(7.0)
    _move(game, foe)


STEPS = {
    Kind.NEEDLER: _step_needler,
    Kind.WEAVER: _step_weaver,
    Kind.BELLMAW: _step_bellmaw,
    Kind.SHOAL: _step_fish,
}


def step_undertow(game: Game) -> None:
    """Runs straight after the courier moves, so the pull is part of its flight."""
    p = game.player
    tow = game.undertow
    active = game.flying and game.dash <= 0
    if tow is None:
        watching = active and game.wave >= rules.UNDERTOW_FROM and game.rest <= 0
        slow = watching and game.shield <= 0 and abs(p.vx) < rules.STALL_SPEED
        # Slowing briefly is fine: the count drains twice as fast as it builds.
        game.stall = game.stall + STEP if slow else max(0.0, game.stall - 2 * STEP)
        if game.stall > rules.STALL_TIME:
            game.stall = 0.0
            game.undertow = Undertow(wrap(p.x - p.facing * rules.UNDERTOW_START), p.y)
            game.emit(Event.UNDERTOW, game.undertow)
        return

    tow.remember()
    game.stall = game.stall + STEP if abs(p.vx) > rules.ESCAPE_SPEED else 0.0
    if not game.flying or game.rest > 0 or game.stall > rules.ESCAPE_TIME:
        tow.leaving = True
    tow.power += STEP / 1.2 * (-1 if tow.leaving else 1)
    tow.power = min(tow.power, 1.0)
    if tow.power <= 0:
        game.undertow, game.stall = None, 0.0
        return
    gap, rise = delta(tow.x, p.x), p.y - tow.y
    away = max(hypot(gap, rise), 1.0)
    tow.x = wrap(tow.x + gap / away * rules.UNDERTOW_SPEED * STEP)
    tow.y += rise / away * rules.UNDERTOW_SPEED * STEP
    if active and away < rules.UNDERTOW_REACH:
        pull = tow.power * (1 - away / rules.UNDERTOW_REACH)
        p.vx -= gap / away * pull * rules.UNDERTOW_PULL * STEP
        p.y -= rise / away * pull * rules.UNDERTOW_LIFT * STEP
        p.stay_in_water()


def make_barb(foe, vx: float, vy: float) -> Barb:
    return Barb(foe.x, foe.y, vx=vx, vy=vy, life=rules.BARB_LIFE)
