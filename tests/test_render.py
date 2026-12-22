import numpy as np
import pytest
import wgpu

from emberline.render.offscreen import render_image
from emberline.render.renderer import Renderer, request_device
from emberline.render.shapes import INSTANCE, Shape, ShapeBatch
from emberline.render.sparks import CAPACITY, PARTICLE, Sparks
from emberline.render.text import GLYPHS, draw_text
from emberline.render.view import MAX_LIGHTS, View, draw_game
from emberline.sim.foes import Foe, Kind
from emberline.sim.game import Game
from emberline.sim.world import WORLD_W


@pytest.fixture(scope="module")
def device():
    try:
        return request_device()
    except RuntimeError as error:
        pytest.skip(f"no GPU: {error}")


def test_instance_layout_matches_shader():
    assert INSTANCE.itemsize == 48
    assert [INSTANCE.fields[n][1] for n in INSTANCE.names] == [0, 8, 16, 20, 24, 28, 32]


def test_batch_rejects_overflow():
    batch = ShapeBatch(1)
    batch.add(Shape.ORB, (0, 0), (1, 1), (1, 1, 1, 1))
    with pytest.raises(ValueError):
        batch.add(Shape.ORB, (0, 0), (1, 1), (1, 1, 1, 1))


@pytest.mark.parametrize("shape", list(Shape))
def test_every_shape_draws_inside_its_bounds(device, shape):
    batch = ShapeBatch(4)
    batch.add(shape, (0, 0), (200, 200), (1, 1, 1, 1))
    lit = render_image(device, batch, 270, 270)[..., :3].max(axis=2) > 60
    ys, xs = np.nonzero(lit)
    assert len(xs) > 50
    assert min(xs.min(), ys.min()) >= 83 and max(xs.max(), ys.max()) <= 186


def test_position_is_y_up(device):
    batch = ShapeBatch(4)
    batch.add(Shape.ORB, (270, 270), (40, 40), (1, 1, 1, 1))
    image = render_image(device, batch, 200, 200)
    assert image[50, 150, 0] > 200
    assert image[150, 50, 0] < 60


def test_empty_batch(device):
    assert render_image(device, ShapeBatch(4), 64, 64)[..., 0].max() < 60


def test_lost_device_raises_instead_of_aborting(device):
    lost = request_device()  # depends on `device` only to skip when there is no GPU
    renderer = Renderer(lost, "rgba8unorm-srgb")
    renderer.check_device()
    lost.destroy()
    with pytest.raises(wgpu.GPUError):
        renderer.check_device()


def test_sea_has_no_seam(device):
    """One full lap must bring every layer back to the same picture."""
    game = Game()

    def sea(camera):
        image = render_image(
            device, ShapeBatch(4), 640, 360, 3.0, View(camera), game.terrain.heights
        )
        return image[..., :3].astype(int)

    start = sea(0.0)
    assert np.abs(start - sea(WORLD_W)).max() <= 3
    assert np.abs(start - sea(WORLD_W / 2)).max() > 10  # the picture does change on the way


def test_drawn_seabed_matches_collision(device):
    game = Game()
    lit = render_image(device, ShapeBatch(4), 640, 360, 0.0, View(5000.0), game.terrain.heights)
    for column in (100, 320, 540):
        x = 5000.0 + (column + 0.5 - 320) * 3
        row = 180 - game.terrain.height(x) / 3
        edge = lit[int(row) - 6 : int(row) + 7, column, 1].astype(int)
        assert abs(int(np.argmax(np.diff(edge))) - 5) <= 2


def test_water_is_lit_all_the_way_up(device):
    heights = Game().terrain.heights
    image = render_image(device, ShapeBatch(4), 320, 180, 0.0, View(), heights)
    assert image[:90, :, 2].min() > 20


def test_blackout_hides_the_sea_except_near_light(device):
    lights = np.zeros((MAX_LIGHTS, 4), np.float32)
    lights[0] = (0, 200, 250, 0.9)
    heights = Game().terrain.heights
    image = render_image(
        device, ShapeBatch(4), 320, 180, 0.0, View(0.0, 1.0, lights), heights
    ).astype(int)
    assert image[50, 160, :3].max() > 25
    assert image[50, 5, :3].max() < 6


def test_text_covers_everything_the_game_says():
    source = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 -+./:%?"
    assert set(source) == set(GLYPHS)
    batch = ShapeBatch()
    draw_text(batch, "Wave 12", 100, 0, 5.0, (1, 1, 1, 1), 1.0)
    right = (batch.active["pos"][:, 0]).max()
    assert 90 < right <= 100


def test_every_screen_fits_in_the_batch():
    batch = ShapeBatch()
    game = Game()
    for state in ("start", "held", "blackout", "over"):
        game.wave_time = 0.0 if state == "start" else 9.0
        game.rest = 1.0 if state == "held" else 0.0
        game.dark_time = 1.0 if state == "blackout" else 0.0
        game.lives = 0 if state == "over" else 8
        game.score = 9_999_999
        draw_game(game, batch, 0.5, 960.0)
        assert batch.count < len(batch.data) * 0.6


def test_particle_layout_matches_shader():
    assert PARTICLE.itemsize == 48
    assert [PARTICLE.fields[n][1] for n in PARTICLE.names] == [0, 8, 16, 32, 36, 40, 44]


def test_particles_fly_fade_and_cross_the_seam(device):
    sparks = Sparks()
    sparks.add(0.0, (WORLD_W - 100, 0), (400, 0), (1, 1, 1, 1), 1.0, 30.0, 0.01, 1)

    def brightest(time):
        view = View(0.0)  # the camera sits exactly on the seam
        image = render_image(device, ShapeBatch(4), 480, 270, time, view, None, sparks)
        row = image[100:170, :, 0].max(axis=0).astype(int)
        return int(row.argmax()), int(row.max())

    column, light = brightest(0.05)
    assert abs(column - (240 - 80 / 4)) < 6 and light > 150
    column, light = brightest(0.6)
    assert abs(column - (240 + 140 / 4)) < 8 and light > 60
    assert brightest(1.01)[1] < 40


def test_only_new_particles_are_sent_and_the_ring_buffer_wraps(device):
    sparks = Sparks()
    renderer = Renderer(device, "rgba8unorm-srgb")
    for n in (10, CAPACITY - 15, 20, 0, 3):
        sparks.add(0.0, (n, 1), (0, 0), (1, 1, 1, 1), 1.0, 1.0, 1.0, n)
        renderer._send_particles(sparks)
        assert renderer.sent_total == sparks.total
    held = device.queue.read_buffer(_readable_copy(device, renderer.particle_buffer))
    assert bytes(held) == sparks.data.tobytes()


def _readable_copy(device, buffer):
    usage = wgpu.BufferUsage
    copy = device.create_buffer(size=buffer.size, usage=usage.COPY_DST | usage.COPY_SRC)
    encoder = device.create_command_encoder()
    encoder.copy_buffer_to_buffer(buffer, 0, copy, 0, buffer.size)
    device.queue.submit([encoder.finish()])
    return copy


def test_bloom_spreads_light_but_is_capped(device):
    batch = ShapeBatch(4)
    batch.add(Shape.ORB, (0, 0), (60, 60), (3, 3, 3, 1))
    plain = render_image(device, batch, 270, 270).astype(int)
    bloomed = render_image(device, batch, 270, 270, bloom=1.0).astype(int)
    assert bloomed[135, 165, 0] > plain[135, 165, 0] + 15
    blinding = render_image(device, batch, 270, 270, bloom=100.0)
    assert blinding[135, 175, 0] < 190  # even absurd glow leaves room to see things


def test_hud_is_not_blurred(device):
    batch = ShapeBatch(4)
    batch.hud_start = 0
    batch.add(Shape.ORB, (0, 0), (60, 60), (1, 1, 1, 1))
    plain = render_image(device, batch, 200, 200)
    assert np.array_equal(plain, render_image(device, batch, 200, 200, bloom=1.0))


def test_bellmaw_shows_clearly_when_it_can_be_hurt(device):
    """Its centre must stand out from its body, even with bloom."""
    game = Game()
    game.siphons.clear()
    x = game.player.x + 320
    maw = Foe(x, 100.0, kind=Kind.BELLMAW, health=3, inhaling=False, charge=0.0)
    game.foes.append(maw)
    batch = ShapeBatch()
    view = draw_game(game, batch, 1.0)
    image = render_image(device, batch, 960, 540, 0.0, view, None, None, 1.0).astype(int)
    row, column = 270 - 50, 480
    centre, body = image[row, column, :3].sum(), image[row, column + 22, :3].sum()
    assert centre > body * 1.6
