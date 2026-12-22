"""Lives, scoring, waves and the blackout."""

from itertools import pairwise

import pytest

from emberline.sim import rules
from emberline.sim.autopilot import autopilot
from emberline.sim.entities import Barb, Ember, Event, Mood, Siphon
from emberline.sim.game import LANTERNS, Game
from emberline.sim.player import Controls

IDLE = Controls()


@pytest.fixture
def game():
    game = Game()
    game.siphons.clear()
    game.spawn_timer = 1e9
    game.shield = 0.0
    return game


def events(game):
    return [e[0] for e in game.events]


def darken(game):
    for lamp in game.lanterns:
        lamp.lit, lamp.light = False, 0.0
    game.lost = LANTERNS


def test_touching_a_siphon_costs_a_life_and_drops_the_ember(game):
    p = game.player
    game.lanterns[0].lit = False
    game.embers.append(Ember(p.x, p.y, carried=True))
    game.siphons.append(Siphon(p.x + 20, p.y))
    game.step(IDLE)
    assert Event.HIT in events(game)
    assert game.lives == rules.LIVES - 1 and not game.flying
    assert not game.siphons and game.carried is None and len(game.embers) == 1
    for _ in range(int(rules.RESPAWN_TIME * 60) + 2):
        game.step(IDLE)
    assert game.flying and game.shield > 0


def test_shield_protects_after_returning(game):
    game.shield = 1.0
    game.barbs.append(Barb(game.player.x, game.player.y, life=0.5))
    for _ in range(20):
        game.step(IDLE)
    assert game.lives == rules.LIVES


def test_barb_hits(game):
    game.barbs.append(Barb(game.player.x + 60, 0.0, vx=-rules.BARB_SPEED, life=1.0))
    for _ in range(10):
        game.step(IDLE)
    assert game.lives == rules.LIVES - 1 and not game.barbs


@pytest.mark.parametrize("wave, spits", [(1, False), (rules.BARBS_FROM, True)])
def test_barbs_start_on_the_right_wave(game, wave, spits):
    game.wave = wave
    game.siphons.append(Siphon(game.player.x + 600, 200.0))
    seen = set()
    for _ in range(60):
        game.step(IDLE)
        seen.update(events(game))
    assert (Event.SPIT in seen) == spits


def test_points_and_extra_life(game):
    game.score = rules.EXTRA_LIFE_EVERY - 50
    p = game.player
    game.siphons.append(Siphon(p.x + 300, p.y))
    game.step(Controls(fire=True))
    for _ in range(10):
        game.step(IDLE)
    assert game.score == rules.EXTRA_LIFE_EVERY - 50 + rules.KILL_POINTS
    assert game.lives == rules.LIVES + 1


def test_wave_ends_pays_and_leads_to_a_harder_one(game):
    game.left = 0
    game.lanterns[4].lit, game.lost = False, 1
    game.step(IDLE)
    assert Event.WAVE_HELD in events(game)
    assert game.score == game.bonus == rules.LANTERN_BONUS * 9
    assert all(lamp.lit for lamp in game.lanterns) and game.lost == 0
    for _ in range(int(rules.REST_TIME * 60) + 2):
        game.step(IDLE)
    assert game.wave == 2 and game.siphons


def test_waves_never_get_easier():
    plans = [rules.wave_plan(n) for n in range(1, 40)]
    for a, b in pairwise(plans):
        assert b.count >= a.count and b.at_once >= a.at_once
        assert b.interval <= a.interval and b.pace >= a.pace


def test_blackout_always_offers_a_way_back(game):
    darken(game)
    game.step(IDLE)
    assert Event.BLACKOUT in events(game)
    for _ in range(int(rules.HOARD_DELAY * 60) + 2):
        game.step(IDLE)
    carriers = [s for s in game.siphons if s.mood is Mood.FLEE]
    assert len(carriers) == 1 and game.lost == LANTERNS - 1 and game.darkness > 0.9

    game._kill(carriers[0])
    game.embers[0].carried = True
    lamp = game.lanterns[5]
    p = game.player
    p.x, p.y = lamp.x, lamp.y
    game.step(IDLE)
    assert lamp.lit and not game.blackout and game.dark_time == 0


def test_siphons_hunt_the_courier_in_a_blackout(game):
    darken(game)
    game.siphons.append(Siphon(game.player.x + 900, 0.0))
    for _ in range(60 * 8):
        game.step(IDLE)
        if game.lives < rules.LIVES:
            return
    raise AssertionError("the siphon never reached the courier")


def test_holding_out_through_a_blackout_brings_light_back(game):
    darken(game)
    game.left = 0
    game.step(IDLE)
    assert sum(lamp.lit for lamp in game.lanterns) == 3


def test_run_ends_and_stays_ended_when_nobody_plays():
    game = Game()
    for _ in range(60 * 400):
        game.step(IDLE)
        if game.over:
            break
    assert game.over
    score = game.score
    for _ in range(600):
        game.step(Controls(1, 0, True))
    assert game.over and game.score == score and not game.flying


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_long_runs_get_through_several_waves(seed):
    game = Game(spawn_seed=seed)
    game.lives = 10_000
    for _ in range(60 * 240):
        game.step(autopilot(game))
    assert game.wave >= 3
