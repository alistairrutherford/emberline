import numpy as np
import pytest

from emberline.audio.mixer import MAX_VOICES, Mixer
from emberline.audio.soundscape import SOUNDS, Soundscape
from emberline.audio.synth import CHORD, LOOP, RATE, make_loops, make_sounds
from emberline.sim.entities import Event
from emberline.sim.game import LANTERNS, Game
from emberline.sim.player import Controls
from emberline.sim.world import wrap


@pytest.fixture(scope="module")
def bank():
    return make_sounds(), make_loops()


@pytest.fixture
def mixer(bank):
    return Mixer(*bank)


def quiet_game():
    game = Game()
    game.siphons.clear()
    game.spawn_timer = 1e9
    return game


def test_every_event_has_a_sound(bank):
    sounds, _ = bank
    assert set(SOUNDS.values()) | {"fire0", "fire1", "fire2"} == set(sounds)


def test_sounds_are_clean(bank):
    for name, sound in bank[0].items():
        assert np.isfinite(sound).all(), name
        assert 0.1 < np.abs(sound).max() <= 0.6, name
        assert abs(sound[0]) < 0.01 and abs(sound[-1]) < 0.01, name  # no clicks
        assert len(sound) <= 3 * RATE, name


def test_loops_are_seamless(bank):
    loops = bank[1]
    assert loops.shape[1] == LOOP and np.isfinite(loops).all()
    for row in loops:
        assert abs(row[0] - row[-1]) <= np.abs(np.diff(row)).max() * 1.5


def test_output_does_not_depend_on_block_size(bank):
    def run(blocks):
        mixer = Mixer(*bank)
        mixer.set_gains(np.full((len(bank[1]), 2), 0.02))
        mixer.gains = mixer.target
        mixer.play("relit", 0.8, -0.5)
        return np.concatenate([mixer.render(n) for n in blocks])

    whole = run([6000])
    assert np.allclose(whole, run([512] * 11 + [368]), atol=1e-5)
    assert whole.shape == (6000, 2)


def test_loop_position_wraps(mixer):
    mixer.set_gains(np.full((len(mixer.target), 2), 0.05))
    mixer.position = LOOP - 100
    out = mixer.render(512)
    assert mixer.position == 412
    assert np.abs(np.diff(out[:, 0])).max() < 0.05


def test_loud_moments_never_clip(mixer):
    for name in list(mixer.sounds) * 3:
        mixer.play(name)
    out = mixer.render(9000)
    assert len(mixer.voices) <= MAX_VOICES
    assert np.abs(out).max() < 1.0


def test_pan_and_mute(mixer):
    mixer.play("kill", 1.0, -1.0)
    out = mixer.render(4000)
    assert np.abs(out[:, 0]).max() > 0.1 and np.abs(out[:, 1]).max() < 1e-3
    mixer.volume = 0.0
    mixer.render(512)
    mixer.play("hit")
    assert np.abs(mixer.render(2000)).max() == 0


def test_each_dark_lantern_removes_its_note(mixer):
    game = quiet_game()
    scape = Soundscape(mixer)

    def level(note):
        scape.update(game, False)
        mixer.render(512)
        sound = mixer.render(RATE).sum(axis=1)
        spectrum = np.abs(np.fft.rfft(sound * np.hanning(RATE)))
        return spectrum[round(note) - 1 : round(note) + 2].max()

    full = level(CHORD[4])
    game.lanterns[4].light = 0.0
    assert level(CHORD[4]) < full * 0.35
    for lamp in game.lanterns:
        lamp.light = 0.0
    scape.update(game, False)
    assert not mixer.target[:LANTERNS].any()


def test_events_are_placed_and_not_repeated(mixer):
    game = quiet_game()
    scape = Soundscape(mixer)
    game.step(Controls())
    right = wrap(game.player.x + game.camera.offset + 1500)
    game.events[:] = [(Event.KILL, right, 0.0), (Event.KILL, right, 0.0)]
    scape.step(game)
    assert len(mixer.pending) == 1
    _, _, left_gain, right_gain = mixer.pending[0]
    assert right_gain > left_gain * 3


def test_pausing_silences_the_layers(mixer):
    scape = Soundscape(mixer)
    scape.update(quiet_game(), False)
    assert mixer.target.any()
    scape.update(quiet_game(), True)
    assert not mixer.target.any()
