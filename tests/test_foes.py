"""Each creature, the flare and the slipstream."""

from itertools import pairwise

import pytest

from emberline.sim import rules
from emberline.sim.entities import Barb, Ember, Event, Mood, Siphon
from emberline.sim.foes import Foe, Kind, Thread, Undertow, arrive
from emberline.sim.game import Game, wave_foes
from emberline.sim.player import Controls
from emberline.sim.world import WORLD_W, delta, wrap

IDLE = Controls()
RIGHT = Controls(1)


@pytest.fixture
def game():
    game = Game()
    game.siphons.clear()
    game.spawn_timer = 1e9
    game.shield = 0.0
    game.player.x = WORLD_W - 900  # so that most tests cross the seam
    game.step(IDLE)
    return game


def play(game, seconds, controls=IDLE):
    """Step and return every event seen."""
    seen = set()
    for _ in range(int(seconds * 60)):
        game.step(controls)
        seen.update(e[0] for e in game.events)
    return seen


def test_needler_takes_station_ahead_at_full_speed(game):
    arrive(game, Kind.NEEDLER)
    game.shield = 99
    play(game, 8, RIGHT)
    ahead = delta(game.player.x, game.foes[0].x)
    assert 350 < ahead < 900


@pytest.mark.parametrize("change_speed", [False, True])
def test_needles_hit_a_steady_course_but_miss_a_change(game, change_speed):
    p = game.player
    p.vx = p.tuning.top_speed
    needler = Foe(wrap(p.x + 640), 120.0, kind=Kind.NEEDLER, vx=p.vx, timer=0.01)
    game.foes.append(needler)
    game.step(RIGHT)
    assert len(game.barbs) == 1
    game.foes.clear()
    play(game, 1.6, Controls(-1) if change_speed else RIGHT)
    assert (game.lives < rules.LIVES) != change_speed


def test_weaver_strings_threads_near_lanterns_and_they_die_with_it(game):
    arrive(game, Kind.WEAVER)
    game.shield = 99
    play(game, 25)
    assert 1 <= len(game.threads) <= rules.THREADS_EACH
    for thread in game.threads:
        assert min(abs(delta(lamp.x, thread.x)) for lamp in game.lanterns) < 400
    game._kill_foe(game.foes[0])
    assert not game.threads


def test_thread_hurts_and_a_beam_cuts_it(game):
    p = game.player
    owner = Foe(5000.0, 0.0, kind=Kind.WEAVER)
    game.threads.append(Thread(wrap(p.x + 500), -200, 100, 400, owner))
    assert Event.CUT in play(game, 0.3, Controls(fire=True))
    assert not game.threads
    game.threads.append(Thread(wrap(p.x - 50), p.y - 50, 100, 100, owner))
    assert Event.HIT in play(game, 0.05)


def test_bellmaw_swallows_then_spits_and_can_be_killed_breathing_out(game):
    p = game.player
    maw = Foe(wrap(p.x + 500), p.y, kind=Kind.BELLMAW, health=rules.BELLMAW_HEALTH, timer=1.0)
    game.foes.append(maw)
    seen = play(game, 0.9, Controls(fire=True))
    assert Event.SWALLOW in seen and maw.health == rules.BELLMAW_HEALTH and maw.swallowed > 0
    game.beams.clear()
    play(game, 0.15)
    assert not maw.inhaling and len(game.barbs) >= 4
    game.barbs.clear()
    assert Event.FOE_DOWN in play(game, 1.0, Controls(fire=True))
    assert not game.foes


def test_shoal_scatters_then_regroups_behind(game):
    arrive(game, Kind.SHOAL)
    game.shield = 99
    p = game.player
    play(game, 6)
    school = game.foes[0].school

    def spread():
        return max(abs(f.y - school.y) for f in game.foes)

    school.timer = 9.0
    play(game, 2)
    calm = spread()
    assert delta(p.x, school.x) * p.facing < -200
    p.facing = -p.facing
    game.step(Controls(fire=True))
    play(game, 0.3)
    assert school.scatter > 0 and spread() > calm * 1.5
    assert game.groups == 1


def test_undertow_comes_only_when_lingering_and_can_be_outrun(game):
    game.wave = rules.UNDERTOW_FROM
    assert Event.UNDERTOW not in play(game, 12, RIGHT)
    for _ in range(60 * 12):
        game.step(IDLE)
        if game.undertow:
            break
    assert game.undertow
    play(game, 1.2)  # a slow reaction to the warning must still be survivable
    assert game.undertow.leaving is False
    play(game, 6, RIGHT)
    assert game.undertow is None and game.lives == rules.LIVES


def test_undertow_bends_flight(game):
    p = game.player
    game.undertow = Undertow(wrap(p.x + 300), p.y + 100, power=1.0)
    y = p.y
    play(game, 0.4)
    assert p.vx > 50 and p.y > y + 5


def test_undertow_never_blocks_the_end_of_a_wave(game):
    game.left = 0
    game.undertow = Undertow(wrap(game.player.x + 3000), 0.0, power=1.0)
    assert Event.WAVE_HELD in play(game, 0.1)
    play(game, 3)
    assert game.undertow is None


def test_flare_clears_the_screen_frees_embers_and_lights_the_scanner(game):
    p = game.player
    near, far = wrap(p.x + 400), wrap(p.x + 3000)
    game.siphons += [Siphon(near, 100, mood=Mood.FLEE), Siphon(far, 100)]
    game.foes += [Foe(near, 200, kind=Kind.BELLMAW, health=3), Foe(far, 0, kind=Kind.WEAVER)]
    game.barbs.append(Barb(near, 0, life=2))
    game.step(Controls(flare=True))
    assert len(game.siphons) == len(game.foes) == len(game.embers) == 1
    assert not game.barbs and game.reveal > 0
    play(game, 0.5, Controls(flare=True))
    assert game.flares == rules.FLARES - 1  # holding the button uses only one


def test_flare_needs_stock(game):
    game.flares = 0
    assert Event.FLARE not in play(game, 0.1, Controls(flare=True))


@pytest.mark.parametrize("facing", [1, -1])
def test_slipstream_crosses_a_quarter_of_the_ring_safely(game, facing):
    p = game.player
    p.facing = facing
    start = p.x
    halfway = Siphon(wrap(start + facing * rules.SLIP_DISTANCE / 2), p.y)
    game.siphons.append(halfway)
    game.lanterns[0].lit = False
    game.embers.append(Ember(p.x, p.y, carried=True))
    seen = play(game, rules.SLIP_TIME, Controls(slip=True))
    assert Event.SLIP in seen and Event.HIT not in seen
    assert abs(delta(start, p.x) * facing - rules.SLIP_DISTANCE) < 260
    assert game.dash == 0 and game.carried and abs(delta(p.x, game.carried.x)) < 120


def test_slipstreaming_again_too_soon_stalls_the_engine(game):
    assert Event.OVERHEAT not in play(game, 0.6, Controls(slip=True))
    game.step(IDLE)
    assert Event.OVERHEAT in play(game, 0.6, Controls(slip=True))
    before = abs(game.player.vx)
    play(game, 0.5, RIGHT)
    assert game.stalled > 0 and abs(game.player.vx) < before
    play(game, 2, RIGHT)
    assert game.stalled == 0 and game.player.vx > 1000


def test_each_creature_is_introduced_before_it_is_combined():
    known = set()
    for number in range(1, 40):
        arriving = set(wave_foes(number))
        assert len(arriving - known) <= 1
        known |= arriving
    assert known == set(Kind)
    late = [len(wave_foes(n)) for n in range(7, 40)]
    assert max(late) <= 6
    assert all(b >= a - 2 for a, b in pairwise(late))
