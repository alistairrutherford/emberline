import numpy as np
import pytest

from emberline.input.devices import Keyboard, shape_stick
from emberline.sim.autopilot import autopilot
from emberline.sim.camera import LEAD
from emberline.sim.clock import STEP, FixedClock
from emberline.sim.game import Game
from emberline.sim.player import Controls
from emberline.sim.terrain import SPACING, Terrain
from emberline.sim.world import CEILING, WORLD_W, delta, wrap


def calm() -> Game:
    """A game with no siphons, for testing flight alone."""
    game = Game()
    game.siphons.clear()
    game.spawn_timer = 1e9
    return game


@pytest.mark.parametrize("fps", [30, 60, 120, 144])
def test_simulation_speed_does_not_depend_on_frame_rate(fps):
    clock = FixedClock()
    steps = sum(clock.advance(1 / fps) for _ in range(fps * 10))
    assert abs(steps - 600) <= 1
    assert 0 <= clock.alpha <= 1


def test_long_stall_is_capped():
    assert FixedClock().advance(10.0) == 15


def test_delta_takes_the_short_way_round():
    assert delta(WORLD_W - 10, 10) == 20
    assert delta(10, WORLD_W - 10) == -20
    assert wrap(-1.0) == WORLD_W - 1
    assert np.allclose(delta(5.0, np.array([0.0, WORLD_W - 5])), [-5, -10])


def test_seabed_joins_up_at_the_seam():
    terrain = Terrain()
    steps = np.abs(np.diff(np.append(terrain.heights, terrain.heights[0])))
    assert steps[-1] <= steps[:-1].max()
    assert terrain.height(-SPACING) == pytest.approx(terrain.height(WORLD_W - SPACING))
    assert terrain.height(WORLD_W) == pytest.approx(terrain.height(0))


@pytest.mark.parametrize("direction", [1, -1])
def test_laps_are_smooth_on_screen(direction):
    game = calm()
    laps, last = 0, None
    for _ in range(60 * 30):
        before = game.player.x
        game.step(Controls(direction, 0))
        laps += abs(game.player.x - before) > WORLD_W / 2
        for alpha in (0.0, 0.5):
            pose, camera = game.interpolated(alpha)
            assert 0 <= camera < WORLD_W
            on_screen = delta(camera, pose.x)
            if last is not None:
                assert abs(on_screen - last[0]) < 15
                assert abs(delta(last[1], camera)) < 40
            last = (on_screen, camera)
    assert laps >= 2


def test_flight_reaches_top_speed_coasts_and_reverses():
    game = calm()
    p = game.player
    for _ in range(300):
        game.step(Controls(1, 0))
    assert 0.98 * p.tuning.top_speed < p.vx <= p.tuning.top_speed
    for _ in range(30):
        game.step(Controls())
    assert p.vx > 0.4 * p.tuning.top_speed  # still coasting after half a second
    game.step(Controls(-1, 0))
    assert p.facing == -1 and p.vx > 0  # turns at once, momentum carries on
    ticks = 0
    while p.vx > 0:
        game.step(Controls(-1, 0))
        ticks += 1
    assert ticks * STEP < 0.7


def test_camera_eases_across_without_overshoot():
    game = calm()
    offsets = []
    for _ in range(120):
        game.step(Controls(-1, 0))
        offsets.append(game.camera.offset)
    assert np.all(np.diff(offsets) <= 1e-9)
    assert offsets[-1] == pytest.approx(-LEAD, abs=2)
    assert min(offsets) >= -LEAD - 1e-6


@pytest.mark.parametrize("climb", [1, -1])
def test_courier_stays_between_seabed_and_ceiling(climb):
    game = calm()
    p = game.player
    for _ in range(1200):
        game.step(Controls(1, climb))
        assert game.terrain.height(p.x) < p.y <= CEILING


def test_same_inputs_give_same_state():
    a, b = Game(), Game()
    for _ in range(1800):
        a.step(autopilot(a))
        b.step(autopilot(b))
    assert a.pose == b.pose
    assert a.siphons == b.siphons and a.embers == b.embers and a.lanterns == b.lanterns


def test_latest_key_wins_and_quick_taps_count():
    keys = Keyboard()
    keys.press("ArrowRight")
    keys.press("a")
    assert keys.sample().x == -1
    keys.release("A")  # shift changed while held
    assert keys.sample().x == 1
    keys.release("ArrowRight")
    assert keys.sample() == Controls()
    keys.press("ArrowUp")
    keys.release("ArrowUp")
    assert keys.sample().y == 1
    assert keys.sample().y == 0


def test_stick_dead_zone():
    assert shape_stick(0.15) == 0
    assert 0 < shape_stick(0.3) < 0.2
    assert shape_stick(-1.0) == -1
