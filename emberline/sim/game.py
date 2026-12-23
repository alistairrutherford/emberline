"""The whole simulation. It has no window or GPU code."""

from math import exp, hypot, pi, sin
from typing import NamedTuple

import numpy as np

from . import rules
from .camera import Camera
from .clock import STEP
from .entities import Barb, Beam, Ember, Event, Lantern, Mood, Mover, Siphon
from .foes import POINTS as FOE_POINTS
from .foes import Foe, Kind, Thread, Undertow, arrive, make_barb, step_foes, step_undertow
from .player import Controls, Player
from .terrain import Terrain
from .world import CEILING, WORLD_W, delta, wrap

LANTERNS = 10
SECTOR_W = WORLD_W / LANTERNS
RIFTS = (0.0, WORLD_W / 2)  # both fall midway between two lanterns
POINTS = {
    Mood.ROAM: rules.KILL_POINTS,
    Mood.DRAIN: rules.SAVE_POINTS,
    Mood.FLEE: rules.CARRIER_POINTS,
}
TURN_RATE = 22.0  # per second; visual only, facing itself flips at once


INTRODUCTIONS = {
    3: [Kind.NEEDLER],
    4: [Kind.SHOAL],
    5: [Kind.WEAVER, Kind.WEAVER],
    6: [Kind.BELLMAW],
}
# Later waves pair creatures whose answers conflict.
COMBINATIONS = [
    [Kind.NEEDLER, Kind.WEAVER],
    [Kind.BELLMAW, Kind.SHOAL],
    [Kind.WEAVER, Kind.BELLMAW, Kind.NEEDLER],
    [Kind.SHOAL, Kind.NEEDLER, Kind.NEEDLER],
]


def wave_foes(number: int) -> list[Kind]:
    if number <= max(INTRODUCTIONS):
        return list(INTRODUCTIONS.get(number, []))
    later = number - max(INTRODUCTIONS) - 1
    extra = COMBINATIONS[(later + 1) % len(COMBINATIONS)][: min(later // 2, 3)]
    return COMBINATIONS[later % len(COMBINATIONS)] + extra


class Pose(NamedTuple):
    """Everything about the courier and camera that is smoothed between steps."""

    x: float
    y: float
    camera_offset: float
    turn: float  # -1 facing left .. 1 facing right
    pitch: float


def sector(x):
    """Index of the lantern whose light covers this part of the ring."""
    return (wrap(x) // SECTOR_W) % LANTERNS


def between(mover: Mover, alpha: float) -> tuple[float, float]:
    """A mover's position smoothed between the last two steps."""
    x = mover.old_x + delta(mover.old_x, mover.x) * alpha
    return wrap(x), mover.old_y + (mover.y - mover.old_y) * alpha


class Game:
    def __init__(
        self,
        seed: int = 1,
        spawn_seed: int = 1,
        difficulty: str = "standard",
        start_wave: int = 1,
    ):
        self.difficulty = difficulty
        self.terrain = Terrain(seed)
        self.rng = np.random.default_rng(spawn_seed)
        self.player = Player(self.terrain)
        self.camera = Camera()
        self.tick = 0
        self.turn = 1.0
        self.pose = self.previous = self._pose()

        middles = [(i + 0.5) * SECTOR_W for i in range(LANTERNS)]
        self.lanterns = [Lantern(x, self.terrain.height(x) + 72.0) for x in middles]
        self.siphons: list[Siphon] = []
        self.beams: list[Beam] = []
        self.embers: list[Ember] = []
        self.events: list[tuple[Event, float, float]] = []  # from the latest step only
        self.lost = 0
        self.reload = 0.0
        self.barbs: list[Barb] = []

        self.score = 0
        self.lives = rules.DIFFICULTIES[difficulty].lives
        self.respawn = 0.0  # seconds until the courier returns; 0 while flying
        self.shield = rules.SHIELD_TIME

        self.foes: list[Foe] = []
        self.threads: list[Thread] = []
        self.undertow: Undertow | None = None
        self.stall = 0.0  # how long the courier has lingered, or outrun the undertow

        self.flares = rules.FLARES
        self.flash = 0.0  # 1 as a flare goes off, easing to 0
        self.reveal = 0.0  # seconds the whole scanner stays lit
        self.dash = 0.0  # seconds left in the slipstream
        self.heat = 0.0  # going past 1 stalls the engine
        self.stalled = 0.0
        self.held = Controls()  # last step's controls, to spot new presses

        self.dark_time = 0.0  # seconds since the last lantern went out; 0 while any is lit
        self.darkness = 0.0  # 0..1, eased for drawing
        self.hoard_timer = rules.HOARD_DELAY
        self.rest = 0.0  # seconds left between waves
        self.bonus = self.returned = 0  # results of the last wave
        self.start_wave = start_wave
        self._start_wave(start_wave)

    @property
    def time(self) -> float:
        return self.tick * STEP

    @property
    def carried(self) -> Ember | None:
        return next((e for e in self.embers if e.carried), None)

    @property
    def over(self) -> bool:
        return self.lives <= 0

    @property
    def flying(self) -> bool:
        return self.respawn <= 0 and not self.over

    @property
    def blackout(self) -> bool:
        return not any(lamp.lit for lamp in self.lanterns)

    def step(self, controls: Controls) -> None:
        self.previous = self.pose
        self.events.clear()
        self.tick += 1
        for mover in (*self.siphons, *self.beams, *self.embers, *self.barbs, *self.foes):
            mover.remember()

        self._step_lives()
        self._step_courier(controls)
        step_undertow(self)
        self.camera.step(self.player.facing)
        self.turn += (self.player.facing - self.turn) * (1 - exp(-TURN_RATE * STEP))
        self.pose = self._pose()

        self._step_siphons()
        step_foes(self)
        self._step_barbs()
        self._step_beams(controls.fire and self.flying and self.dash <= 0)
        self._step_embers()
        self._step_lanterns()
        self._check_contact()
        self._step_blackout()
        self._step_wave()

    def emit(self, event: Event, at) -> None:
        self.events.append((event, at.x, at.y))

    def _award(self, points: int) -> None:
        if self.over:
            return
        before = self.score // rules.EXTRA_LIFE_EVERY
        self.score += points
        gained = self.score // rules.EXTRA_LIFE_EVERY - before
        if gained:
            self.lives += gained
            self.flares += gained
            self.emit(Event.EXTRA_LIFE, self.player)

    # Flying, slipstream and flare

    def _step_courier(self, controls: Controls) -> None:
        self.heat = max(0.0, self.heat - rules.COOL_RATE * STEP)
        self.stalled = max(0.0, self.stalled - STEP)
        self.flash = max(0.0, self.flash - STEP / 0.7)
        self.reveal = max(0.0, self.reveal - STEP)
        if not self.flying:
            self.player.thrust = self.dash = 0.0
            self.held = controls
            return
        if controls.slip and not self.held.slip and self.dash <= 0 and self.stalled <= 0:
            self.dash = rules.SLIP_TIME
            self.heat += rules.SLIP_HEAT
            self.emit(Event.SLIP, self.player)
        if controls.flare and not self.held.flare and self.flares:
            self._fire_flare()
        self.held = controls

        if self.dash > 0:
            self.dash -= STEP
            self.player.slipstream(rules.SLIP_DISTANCE / rules.SLIP_TIME)
            if self.dash <= 1e-9:
                self.dash = 0.0
                self.shield = max(self.shield, rules.SLIP_SHIELD)
                if self.heat > 1:
                    self.stalled = rules.STALLED_TIME
                    self.emit(Event.OVERHEAT, self.player)
            return
        # With the engine out it can still climb, dive and coast.
        self.player.step(Controls(0.0, controls.y) if self.stalled > 0 else controls)

    def _fire_flare(self) -> None:
        self.flares -= 1
        self.flash = 1.0
        self.reveal = rules.REVEAL_TIME
        self.emit(Event.FLARE, self.player)
        middle = self.player.x + self.camera.offset

        def caught(thing) -> bool:
            return abs(delta(middle, thing.x)) < rules.FLARE_REACH

        for siphon in [s for s in self.siphons if caught(s)]:
            self._kill(siphon)
            self._award(POINTS[siphon.mood])
        for foe in [f for f in self.foes if caught(f)]:
            self._kill_foe(foe)
        self.threads = [t for t in self.threads if not caught(t)]
        self.barbs = [b for b in self.barbs if not caught(b)]
        if self.undertow:
            self.undertow.leaving = True

    # Creatures

    def spit(self, foe, vx: float, vy: float) -> None:
        if len(self.barbs) < rules.MAX_BARBS:
            self.barbs.append(make_barb(foe, vx, vy))
            self.emit(Event.SPIT, foe)

    def _kill_foe(self, foe: Foe) -> None:
        self.foes.remove(foe)
        self.threads = [t for t in self.threads if t.owner is not foe]
        self._award(FOE_POINTS[foe.kind])
        self.emit(Event.FOE_DOWN, foe)

    @property
    def groups(self) -> int:
        """Creatures in play, counting each shoal once."""
        return len({id(f.school) if f.school else id(f) for f in self.foes})

    # Waves

    def _start_wave(self, number: int) -> None:
        self.wave = number
        self.plan = rules.wave_plan(number, self.difficulty)
        self.wave_time = 0.0
        self.left = self.plan.count  # siphons still to arrive
        self.queue = wave_foes(number)  # creatures still to arrive
        self.foe_timer = 6.0
        self.spawn_timer = self.plan.interval
        for _ in range(self.plan.at_once - 1):
            self._spawn()

    def _step_wave(self) -> None:
        if self.over:
            return
        self.wave_time += STEP
        if self.rest > 0:
            self.rest -= STEP
            if self.rest <= 0:
                self._start_wave(self.wave + 1)
            return
        waiting = self.left or self.queue
        if not (waiting or self.siphons or self.embers or self.foes):
            self._finish_wave()
            return
        self.foe_timer -= STEP
        if self.queue and self.foe_timer <= 0 and self.groups < 3:
            self.foe_timer = 7.0
            arrive(self, self.queue.pop(0))
        self.spawn_timer -= STEP
        if self.spawn_timer <= 0:
            self.spawn_timer = self.plan.interval
            if self.left and len(self.siphons) < self.plan.at_once:
                self._spawn()

    def _finish_wave(self) -> None:
        self.rest = rules.REST_TIME
        self.barbs.clear()
        lit = sum(lamp.lit for lamp in self.lanterns)
        self.bonus = rules.LANTERN_BONUS * lit * min(self.wave, 5)
        self._award(self.bonus)
        # The rifts give a little back, and more to a ring that has gone completely dark.
        dark = [lamp for lamp in self.lanterns if not lamp.lit]
        self.returned = min(1 if lit else 3, len(dark))
        for lamp in dark[: self.returned]:
            lamp.lit, lamp.light = True, 1.0
            self.lost -= 1
            self.emit(Event.RELIT, lamp)
        self.emit(Event.WAVE_HELD, self.player)

    def _step_blackout(self) -> None:
        if self.blackout:
            if not self.dark_time:
                self.hoard_timer = rules.HOARD_DELAY
                self.emit(Event.BLACKOUT, self.player)
            self.dark_time += STEP
            self._bring_out_ember()
        else:
            self.dark_time = 0.0
        self.darkness += (float(self.blackout) - self.darkness) * (1 - exp(-2.5 * STEP))

    def _bring_out_ember(self) -> None:
        """Keep one ember in play during a blackout, so there is always a way back."""
        in_play = self.embers or any(s.mood is Mood.FLEE for s in self.siphons)
        if in_play or not self.lost or self.rest > 0 or self.over:
            return
        self.hoard_timer -= STEP
        if self.hoard_timer <= 0:
            self.hoard_timer = rules.HOARD_DELAY
            # Start midway between the rifts, for the longest chase, but off screen.
            options = [WORLD_W * f for f in (0.2, 0.3, 0.7, 0.8)]
            far = [x for x in options if abs(delta(self.player.x, x)) > rules.SPAWN_DISTANCE]
            x = min(far, key=lambda x: abs(delta(self.player.x, x)))
            self.siphons.append(Siphon(x, rules.FLEE_HEIGHT, mood=Mood.FLEE))
            self.lost -= 1

    # Lives

    def _step_lives(self) -> None:
        self.shield = max(0.0, self.shield - STEP)
        if self.respawn > 0 and not self.over:
            self.respawn -= STEP
            if self.respawn <= 0:
                self.respawn = 0.0
                p = self.player
                p.y = p.vx = p.vy = 0.0
                self.shield = rules.SHIELD_TIME
                self.previous = self._pose()  # appear in place instead of sliding there
                self.emit(Event.RESPAWN, p)

    def _check_contact(self) -> None:
        if not self.flying or self.shield > 0 or self.dash > 0:
            return
        p = self.player
        siphon = next((s for s in self.siphons if self._near(p, s, rules.CONTACT_DISTANCE)), None)
        barb = next((b for b in self.barbs if self._near(p, b, rules.BARB_RADIUS)), None)
        foe = next(
            (f for f in self.foes if self._near(p, f, f.radius + rules.COURIER_RADIUS)), None
        )
        thread = next((t for t in self.threads if t.distance(p.x, p.y) < rules.THREAD_RADIUS), None)
        tow = self.undertow
        swallowed = tow and tow.power >= 1 and self._near(p, tow, rules.UNDERTOW_RADIUS)
        if not (siphon or barb or foe or thread or swallowed):
            return
        if foe:
            self._kill_foe(foe)
        if thread:
            self.threads.remove(thread)
        if siphon:
            self._kill(siphon)
        if barb:
            self.barbs.remove(barb)
        if self.carried:
            ember = self.carried
            ember.carried, ember.vy, ember.life = False, 0.0, rules.EMBER_LIFE
        self.lives -= 1
        self.respawn = rules.RESPAWN_TIME
        self.emit(Event.HIT, p)

    # Barbs

    def _maybe_spit(self, siphon: Siphon) -> None:
        siphon.aim -= STEP
        p = self.player
        dx, dy = delta(siphon.x, p.x), p.y - siphon.y
        distance = hypot(dx, dy)
        ready = siphon.aim <= 0 and self.wave >= rules.BARBS_FROM and self.flying
        if not ready or not 200 < distance < rules.BARB_SIGHT:
            return
        siphon.aim = rules.BARB_INTERVAL * self.rng.uniform(0.8, 1.4)
        self.spit(siphon, dx / distance * rules.BARB_SPEED, dy / distance * rules.BARB_SPEED)

    def _step_barbs(self) -> None:
        for barb in list(self.barbs):
            barb.x = wrap(barb.x + barb.vx * STEP)
            barb.y += barb.vy * STEP
            barb.life -= STEP
            if barb.life <= 0 or barb.y < self.terrain.height(barb.x):
                self.barbs.remove(barb)

    # Siphons

    def _spawn(self) -> None:
        self.left -= 1
        room = WORLD_W / 2 - rules.SPAWN_DISTANCE
        away = rules.SPAWN_DISTANCE + self.rng.uniform(0, room)
        x = wrap(self.player.x + away * self.rng.choice((-1, 1)))
        y = self.rng.uniform(120.0, CEILING - 20)
        phase, aim = self.rng.uniform(0, 2 * pi), self.rng.uniform(0.5, 2.0)
        self.siphons.append(Siphon(x, y, phase=phase, aim=aim))

    def _step_siphons(self) -> None:
        for siphon in list(self.siphons):
            if siphon.mood is Mood.ROAM:
                self._roam(siphon)
            elif siphon.mood is Mood.DRAIN:
                self._drain(siphon)
            else:
                self._flee(siphon)

    def _roam(self, siphon: Siphon) -> None:
        self._maybe_spit(siphon)
        if siphon.target is None or not self.lanterns[siphon.target].lit:
            siphon.target = self._choose_lantern(siphon)
        if siphon.target is None and self.blackout and self.flying:
            # Nothing left to drink, so they come for the courier.
            dx, dy = delta(siphon.x, self.player.x), self.player.y - siphon.y
            self._swim(siphon, dx, dy, rules.ROAM_SPEED)
            return
        if siphon.target is None:
            direction = 1 if siphon.phase < pi else -1
            self._swim(siphon, direction * rules.ROAM_SPEED, 200.0 - siphon.y, rules.ROAM_SPEED)
            return
        lantern = self.lanterns[siphon.target]
        dx = delta(siphon.x, lantern.x)
        dy = lantern.y + rules.LATCH_HEIGHT - siphon.y
        if hypot(dx, dy) < 14:
            siphon.mood = Mood.DRAIN
            siphon.vx = siphon.vy = 0.0
            return
        # Stay high while travelling, then drop onto the lantern.
        if abs(dx) > 260:
            dy = 180.0 + 60 * sin(self.time * 1.3 + siphon.phase) - siphon.y
        self._swim(siphon, dx * 2.5, dy * 2.5, rules.ROAM_SPEED)

    def _choose_lantern(self, siphon: Siphon) -> int | None:
        taken = {s.target for s in self.siphons if s is not siphon and s.mood is not Mood.FLEE}
        free = [i for i, lamp in enumerate(self.lanterns) if lamp.lit and i not in taken]
        return min(free, key=lambda i: abs(delta(siphon.x, self.lanterns[i].x)), default=None)

    def _drain(self, siphon: Siphon) -> None:
        lantern = self.lanterns[siphon.target]
        lantern.light -= STEP / rules.DRAIN_TIME * self.plan.pace
        if lantern.light <= 0:
            lantern.light, lantern.lit = 0.0, False
            siphon.mood, siphon.target = Mood.FLEE, None
            self.emit(Event.STOLEN, siphon)

    def _flee(self, siphon: Siphon) -> None:
        rift = min(RIFTS, key=lambda x: abs(delta(siphon.x, x)))
        dx = delta(siphon.x, rift)
        floor = self.terrain.height(rift)
        dy = (rules.FLEE_HEIGHT if abs(dx) > 60 else floor - 40) - siphon.y
        self._swim(siphon, dx * 3, dy * 3, rules.FLEE_SPEED)
        if abs(dx) < 60 and siphon.y < floor + 20:
            self.siphons.remove(siphon)
            self.lost += 1
            self.emit(Event.LOST, siphon)

    def _swim(self, siphon: Siphon, vx: float, vy: float, limit: float) -> None:
        """Steer towards a velocity, capped at a top speed."""
        limit *= self.plan.pace
        scale = min(1.0, limit / max(hypot(vx, vy), 1e-6))
        blend = 1 - exp(-rules.STEERING * STEP)
        siphon.vx += (vx * scale - siphon.vx) * blend
        siphon.vy += (vy * scale - siphon.vy) * blend
        siphon.x = wrap(siphon.x + siphon.vx * STEP)
        siphon.y += siphon.vy * STEP

    # Beams

    def _step_beams(self, fire: bool) -> None:
        self.reload -= STEP
        p = self.player
        if fire and self.reload <= 0 and len(self.beams) < rules.MAX_BEAMS:
            self.reload = rules.FIRE_INTERVAL
            speed = rules.BEAM_SPEED + max(p.vx * p.facing, 0.0)
            muzzle = wrap(p.x + p.facing * 40)
            self.beams.append(Beam(muzzle, p.y, direction=p.facing, speed=speed))
            self.emit(Event.FIRE, p)

        for beam in list(self.beams):
            move = beam.speed * STEP
            beam.x = wrap(beam.x + beam.direction * move)
            beam.travelled += move
            victim = self._first_hit(beam, move)
            swept = min(beam.travelled, rules.BEAM_LENGTH + move)
            for thread in list(self.threads):
                if thread.crosses(beam.x, beam.direction, swept, beam.y):
                    self.threads.remove(thread)
                    self.events.append((Event.CUT, beam.x, beam.y))
            if isinstance(victim, Foe):
                self._hit_foe(victim)
            elif victim:
                self._kill(victim)
                self._award(POINTS[victim.mood])
            blocked = beam.y < self.terrain.height(beam.x)
            if victim or blocked or beam.travelled > rules.BEAM_RANGE:
                self.beams.remove(beam)

    def _hit_foe(self, foe: Foe) -> None:
        if foe.kind is Kind.BELLMAW and foe.inhaling:
            foe.swallowed += 1
            self.emit(Event.SWALLOW, foe)
            return
        foe.health -= 1
        if foe.health <= 0:
            self._kill_foe(foe)
        else:
            self.emit(Event.KILL, foe)

    def _first_hit(self, beam: Beam, move: float) -> Siphon | Foe | None:
        """Nearest siphon or creature touched by any part of the beam during this step."""
        # The swept stretch runs from last step's tail to the new tip, never behind the muzzle.
        behind = min(beam.travelled, rules.BEAM_LENGTH + move)
        best, best_ahead = None, 0.0
        targets = [(s, rules.SIPHON_RADIUS, rules.BEAM_REACH_Y) for s in self.siphons]
        targets += [(f, f.radius, f.radius + 12) for f in self.foes]
        for target, radius, reach in targets:
            ahead = delta(beam.x, target.x) * beam.direction
            touching = -behind - radius <= ahead <= radius and abs(target.y - beam.y) <= reach
            if touching and (best is None or ahead < best_ahead):
                best, best_ahead = target, ahead
        return best

    def _kill(self, siphon: Siphon) -> None:
        self.siphons.remove(siphon)
        self.emit(Event.KILL, siphon)
        if siphon.mood is Mood.FLEE:
            self.embers.append(Ember(siphon.x, siphon.y, life=rules.EMBER_LIFE))

    # Embers and lanterns

    def _step_embers(self) -> None:
        p = self.player
        for ember in list(self.embers):
            if ember.carried:
                self._carry(ember)
                continue
            ember.vy += (-rules.EMBER_SINK - ember.vy) * (1 - exp(-2.0 * STEP))
            ember.y = max(ember.y + ember.vy * STEP, self.terrain.height(ember.x) + 14)
            ember.life -= STEP
            if self.flying and self.carried is None and self._near(p, ember, rules.CATCH_DISTANCE):
                ember.carried = True
                self.emit(Event.CAUGHT, ember)
                self._award(rules.CATCH_POINTS)
            elif ember.life <= 0:
                self.embers.remove(ember)
                self.lost += 1
                self.emit(Event.LOST, ember)

    def _carry(self, ember: Ember) -> None:
        """Hang the ember below the courier, and light the first dark lantern it reaches."""
        p = self.player
        blend = 1 - exp(-14 * STEP)
        # Ease the offset, not the position, so it keeps up at any speed.
        offset_x = delta(self.previous.x, ember.old_x)
        offset_y = ember.old_y - self.previous.y
        ember.x = wrap(p.x + offset_x + (-p.facing * 16 - offset_x) * blend)
        ember.y = p.y + offset_y + (-44 - offset_y) * blend
        for lantern in self.lanterns:
            if not lantern.lit and self._near(p, lantern, rules.RELIGHT_DISTANCE):
                lantern.lit, lantern.light = True, 1.0
                self.embers.remove(ember)
                self.emit(Event.RELIT, lantern)
                self._award(rules.RELIGHT_POINTS)
                return

    def _step_lanterns(self) -> None:
        for lantern in self.lanterns:
            lantern.drained = False
        for siphon in self.siphons:
            if siphon.mood is Mood.DRAIN:
                self.lanterns[siphon.target].drained = True
        for lantern in self.lanterns:
            if lantern.lit and not lantern.drained:
                lantern.light = min(1.0, lantern.light + STEP / rules.REGROW_TIME)

    @staticmethod
    def _near(a, b, distance: float) -> bool:
        return hypot(delta(a.x, b.x), a.y - b.y) < distance

    # Drawing support

    def _pose(self) -> Pose:
        p = self.player
        pitch = 0.32 * p.vy / p.tuning.climb_speed
        return Pose(p.x, p.y, self.camera.offset, self.turn, pitch)

    def interpolated(self, alpha: float) -> tuple[Pose, float]:
        """Smoothed pose and the camera's position on the ring."""
        a, b = self.previous, self.pose
        x = wrap(a.x + delta(a.x, b.x) * alpha)
        rest = (p + (q - p) * alpha for p, q in zip(a[1:], b[1:]))
        pose = Pose(x, *rest)
        return pose, wrap(x + pose.camera_offset)
