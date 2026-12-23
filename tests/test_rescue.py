import pytest

from emberline.render.scanner import draw_scanner, visible
from emberline.render.shapes import Shape, ShapeBatch
from emberline.sim import rules
from emberline.sim.autopilot import autopilot
from emberline.sim.entities import Beam, Ember, Event, Mood, Siphon
from emberline.sim.game import LANTERNS, RIFTS, SECTOR_W, Game
from emberline.sim.player import Controls
from emberline.sim.world import WORLD_W, delta, wrap

IDLE = Controls()
FIRE = Controls(fire=True)


@pytest.fixture
def game():
    """A game with no siphons, and none arriving."""
    game = Game()
    game.siphons.clear()
    game.spawn_timer = 1e9
    return game


def run_until(game, event, seconds=60, controls=IDLE):
    for _ in range(int(seconds * 60)):
        game.step(controls)
        if any(e[0] is event for e in game.events):
            return
    raise AssertionError(f"{event} never happened")


@pytest.mark.parametrize("start", [3000.0, WORLD_W - 300.0, 300.0])
@pytest.mark.parametrize("facing", [1, -1])
@pytest.mark.parametrize("gap", [90, 333, 700, 1150])
def test_beam_hits_at_any_distance_even_across_the_seam(game, start, facing, gap):
    p = game.player
    p.x, p.y, p.facing = start, 0.0, facing
    game.siphons.append(Siphon(wrap(start + facing * gap), 30.0))
    game.siphons.append(Siphon(wrap(start - facing * 200), 0.0))  # behind, must survive
    game.step(FIRE)
    for _ in range(30):
        game.step(IDLE)
    assert len(game.siphons) == 1
    assert delta(start, game.siphons[0].x) * facing < 0


def test_beam_hits_only_the_nearest(game):
    p = game.player
    p.x, p.y = 3000.0, 0.0
    near, far = Siphon(3120.0, 0.0), Siphon(3190.0, 0.0)
    game.siphons += [far, near]
    game.step(FIRE)
    for _ in range(30):
        game.step(IDLE)
    assert game.siphons == [far]


def test_beam_does_not_reach_off_screen(game):
    p = game.player
    p.x, p.y = 3000.0, 0.0
    game.siphons.append(Siphon(3000.0 + rules.BEAM_RANGE + 250, 0.0))
    game.step(FIRE)
    for _ in range(40):
        game.step(IDLE)
    assert len(game.siphons) == 1 and not game.beams


def test_holding_fire_repeats_at_the_set_rate(game):
    shots = 0
    for _ in range(120):
        game.step(FIRE)
        shots += sum(e[0] is Event.FIRE for e in game.events)
    assert 14 <= shots <= 19


def test_full_rescue(game):
    lantern = game.lanterns[3]
    game.siphons.append(Siphon(lantern.x + 300, 200.0))
    run_until(game, Event.STOLEN)
    assert not lantern.lit and not visible(game, lantern.x)
    assert visible(game, lantern.x + SECTOR_W)

    siphon = game.siphons[0]
    p = game.player
    p.x, p.y, p.vx = wrap(siphon.x - 400), siphon.y, 0.0
    run_until(game, Event.KILL, 2, FIRE)
    assert len(game.embers) == 1

    ember = game.embers[0]
    p.x, p.y = ember.x, ember.y
    run_until(game, Event.CAUGHT, 1)
    other = game.lanterns[7]
    other.lit, other.light = False, 0.0  # any dark lantern will do, not just the robbed one
    p.x, p.y = other.x, other.y
    run_until(game, Event.RELIT, 1)
    assert other.lit and not lantern.lit and not game.embers


def test_scanner_rings_only_the_unlit_lanterns(game):
    def count(shape):
        batch = ShapeBatch()
        draw_scanner(game, batch, game.player.x, 1.0, 960.0)
        return int((batch.active["kind"] == shape).sum())

    assert count(Shape.RING) == 0
    for i in (2, 3):
        game.lanterns[i].lit, game.lanterns[i].light = False, 0.0
    hidden = count(Shape.ORB)
    assert count(Shape.RING) == 2
    game.siphons.append(Siphon(game.lanterns[2].x + 200, 200.0))
    assert count(Shape.ORB) == hidden  # the ring gives away nothing else
    game.reveal = 1.0
    assert count(Shape.RING) == 2 and count(Shape.ORB) > hidden  # still out while a flare burns
    game.reveal = 0.0
    for lantern in game.lanterns:
        lantern.lit = False
    assert count(Shape.RING) == 10


def test_killing_a_draining_siphon_saves_the_lantern(game):
    lantern = game.lanterns[2]
    siphon = Siphon(lantern.x, lantern.y + rules.LATCH_HEIGHT)
    game.siphons.append(siphon)
    for _ in range(120):
        game.step(IDLE)
    assert lantern.drained and 0 < lantern.light < 1
    game._kill(siphon)
    low = lantern.light
    game.step(IDLE)
    assert not game.embers and lantern.lit and lantern.light > low and not lantern.drained


def test_unstopped_siphon_escapes_down_a_rift(game):
    game.siphons.append(Siphon(game.lanterns[4].x, 0.0))
    run_until(game, Event.LOST)
    x = next(e[1] for e in game.events if e[0] is Event.LOST)
    assert min(abs(delta(x, r)) for r in RIFTS) < 60
    assert game.lost == 1 and not game.siphons


def test_uncaught_ember_burns_out(game):
    game.embers.append(Ember(9000.0, 0.0, life=rules.EMBER_LIFE))
    run_until(game, Event.LOST, rules.EMBER_LIFE + 1)
    assert not game.embers


def test_carried_ember_keeps_up_across_the_seam(game):
    p = game.player
    p.x = WORLD_W - 500
    game.lanterns[0].lit = False
    p.y = 300.0  # too high to relight
    game.step(IDLE)  # settle after moving the courier by hand
    game.embers.append(Ember(p.x, p.y, carried=True))
    for _ in range(200):
        game.step(Controls(1, 1))
        assert abs(delta(p.x, game.embers[0].x)) < 90


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_no_ember_is_ever_duplicated_or_mislaid(seed):
    game = Game(spawn_seed=seed)
    game.lives = 10_000
    seen = set()
    for tick in range(60 * 150):
        # The autopilot naps so that siphons get away with some embers.
        napping = tick % (60 * 45) < 60 * 25
        game.step(IDLE if napping else autopilot(game))
        seen.update(e[0] for e in game.events)
        stolen = sum(s.mood is Mood.FLEE for s in game.siphons)
        lit = sum(lamp.lit for lamp in game.lanterns)
        assert lit + stolen + len(game.embers) + game.lost == LANTERNS
        assert sum(e.carried for e in game.embers) <= 1
        assert len(game.siphons) <= game.plan.at_once + 1  # one more may bring out an ember
        latched = [s.target for s in game.siphons if s.mood is Mood.DRAIN]
        assert len(latched) == len(set(latched))
    rescue = {Event.KILL, Event.STOLEN, Event.CAUGHT, Event.RELIT, Event.LOST}
    assert rescue <= seen  # every part of the loop really was exercised


def test_beam_starts_at_the_courier():
    assert Beam(1.0, 2.0).old_x == 1.0
