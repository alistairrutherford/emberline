"""Settings, best runs, menus, remapping and accessibility options."""

import json
from types import SimpleNamespace

import glfw
import pytest

from emberline import choose_window_system
from emberline.fullscreen import overlap
from emberline.input.devices import (
    ACTIONS,
    BUTTON_NAMES,
    DEFAULT_KEYS,
    PLAYSTATION_NAMES,
    Gamepad,
    Keyboard,
)
from emberline.render.hud import current_hint
from emberline.render.shapes import Shape, ShapeBatch
from emberline.render.view import Style, draw_game
from emberline.settings import KEEP_SCORES, Scores, Settings
from emberline.sim import rules
from emberline.sim.entities import Ember, Mood, Siphon
from emberline.sim.game import Game
from emberline.sim.player import Controls
from emberline.ui.draw import draw_menu
from emberline.ui.menu import TITLES, Menu


@pytest.fixture
def menu(tmp_path):
    return Menu(Settings(briefed=True), Scores(tmp_path))


def choose(menu, label):
    """Move to a row by its label and confirm it."""
    for _ in menu.rows():
        if menu.rows()[menu.cursor].label == label:
            return menu.press("confirm")
        menu.press("down")
    raise AssertionError(f"no row called {label}")


# Settings


def test_settings_survive_a_round_trip(tmp_path):
    settings = Settings(difficulty="fierce", volume=3, calm=True, speed=70)
    settings.bind_key("fire", "x")
    settings.save(tmp_path / "new")
    assert Settings.load(tmp_path / "new") == settings


@pytest.mark.parametrize(
    "text",
    ["", "{", "[]", "null", '{"volume": "loud", "keys": {"fire": []}, "difficulty": "easy"}'],
)
def test_damaged_settings_fall_back_to_defaults(tmp_path, text):
    (tmp_path / "settings.json").write_text(text)
    assert Settings.load(tmp_path) == Settings()


def test_one_bad_setting_does_not_lose_the_rest(tmp_path):
    saved = {"volume": 99, "glow": True, "calm": True, "keys": {"left": ["q"]}}
    (tmp_path / "settings.json").write_text(json.dumps(saved))
    settings = Settings.load(tmp_path)
    assert settings.volume == 10 and settings.glow == 10 and settings.calm
    assert settings.keys == DEFAULT_KEYS


def test_remapping_never_leaves_an_action_without_a_key():
    settings = Settings()
    settings.bind_key("fire", "x")
    settings.bind_key("pause", "X")  # takes fire's only key, so fire gets P in return
    assert settings.keys["pause"] == ["x"] and settings.keys["fire"] == ["p"]
    for action in ACTIONS:
        for key in ("a", "x", "p", " ", "q"):
            settings.bind_key(action, key)
            every = [k for keys in settings.keys.values() for k in keys]
            assert all(settings.keys.values()) and len(every) == len(set(every))
    assert not settings.bind_key("fire", "Escape")


def test_buttons_swap():
    settings = Settings()
    assert settings.bind_button("fire", glfw.GAMEPAD_BUTTON_B)
    assert settings.buttons["flare"] == glfw.GAMEPAD_BUTTON_A
    assert not settings.bind_button("left", glfw.GAMEPAD_BUTTON_A)


def test_new_keys_reach_the_controls():
    settings = Settings()
    settings.bind_key("fire", "x")
    keyboard = Keyboard(settings.keys)
    keyboard.press(" ")
    assert not keyboard.sample().fire
    keyboard.press("X")
    assert keyboard.sample().fire


# Starting from a later wave


def test_a_run_can_start_from_the_last_wave_reached(menu):
    assert menu.rows()[0].label == "PLAY"
    menu.settings.reached = 7
    assert menu.rows()[0].label == "PLAY"  # off until asked for
    choose(menu, "SETTINGS")
    choose(menu, "START FROM")
    assert menu.settings.resume and menu.changed
    assert "7" in menu.rows()[menu.cursor].value
    menu.press("back")
    assert choose(menu, "PLAY FROM WAVE 7") == "start"


def test_the_wave_reached_is_saved_and_kept_sensible(tmp_path):
    Settings(resume=True, reached=9).save(tmp_path)
    assert Settings.load(tmp_path).resume and Settings.load(tmp_path).reached == 9
    for saved, expected in ((0, 1), (-4, 1), ("9", 1), (True, 1), (10**9, 999)):
        (tmp_path / "settings.json").write_text(json.dumps({"reached": saved}))
        assert Settings.load(tmp_path).reached == expected


@pytest.mark.parametrize("wave", [1, 6, 12, 999])
def test_a_later_start_matches_that_wave(wave):
    game = Game(start_wave=wave)
    assert game.wave == game.start_wave == wave and game.score == 0
    assert game.lives == Game().lives
    assert game.plan == rules.wave_plan(wave)
    for _ in range(600):
        game.step(Controls())


# Best runs


def test_best_runs_are_sorted_trimmed_and_saved(tmp_path):
    scores = Scores(tmp_path)
    places = [scores.add("standard", n * 100, 1, 100) for n in range(1, KEEP_SCORES + 3)]
    assert set(places) == {1}
    assert scores.add("standard", 50, 1, 100) is None
    assert scores.add("standard", 0, 1, 100) is None
    assert scores.add("gentle", 50, 1, 80) == 1
    again = Scores(tmp_path)
    assert again.tables == scores.tables
    assert [s.score for s in again.tables["standard"]][:2] == [1000, 900]


def test_damaged_scores_keep_the_good_rows(tmp_path):
    good = {"score": 900, "wave": 3, "speed": 100, "day": "2026-01-01"}
    saved = {"standard": [good, {"score": "?"}, 7], "gentle": 5}
    (tmp_path / "scores.json").write_text(json.dumps(saved))
    scores = Scores(tmp_path)
    assert [s.score for s in scores.tables["standard"]] == [900]
    assert not scores.tables["gentle"]


# Menus


def test_first_play_explains_the_game_once(tmp_path):
    menu = Menu(Settings(), Scores(tmp_path))
    assert choose(menu, "PLAY") is None and menu.screen == "briefing"
    assert menu.press("confirm") == "start"
    assert menu.settings.briefed and menu.changed and not menu.stack
    menu.show_only("title")
    assert choose(menu, "PLAY") == "start"


def test_pause_and_back(menu):
    menu.stack.clear()
    menu.open("pause")
    choose(menu, "SETTINGS")
    assert menu.screen == "settings"
    menu.press("back")
    assert menu.screen == "pause"
    menu.press("back")
    assert not menu.stack
    menu.open("pause")
    assert choose(menu, "END THIS RUN") == "title"


def test_back_never_leaves_the_title(menu):
    menu.press("back")
    assert menu.screen == "title"
    assert choose(menu, "QUIT") == "quit"


def test_adjusting_stops_at_the_limits(menu):
    choose(menu, "SETTINGS")
    for _ in range(20):
        menu.press("right")
    assert menu.settings.volume == 10
    for _ in range(20):
        menu.press("left")
    assert menu.settings.volume == 0 and menu.changed


def test_capturing_a_key(menu):
    choose(menu, "SETTINGS")
    choose(menu, "CONTROLS")
    choose(menu, "FIRE")
    assert menu.capturing == "fire"
    menu.capture_key("Enter")
    assert menu.capturing and menu.notice
    menu.capture_key("x")
    assert not menu.capturing and menu.settings.keys["fire"] == ["x"]
    choose(menu, "FIRE")
    menu.capture_key("Escape")
    assert not menu.capturing and menu.settings.keys["fire"] == ["x"]
    choose(menu, "RESET CONTROLS")
    assert menu.settings.keys == DEFAULT_KEYS


@pytest.mark.parametrize("view_w", [540.0, 720.0, 960.0, 1290.0])  # square to ultrawide
def test_every_screen_draws_and_fits(menu, view_w):
    for i in range(KEEP_SCORES):
        menu.scores.add("standard", 9_999_999 - i, 40, 90)
    menu.place, menu.notice = 1, "NOTICE"
    menu.settings.resume, menu.settings.reached = True, 999
    for screen in TITLES:
        if screen == "over":  # the longer of its two messages
            menu.place, menu.ranked = None, False
        batch = ShapeBatch(8192)
        game = Game()
        game.siphons[0].mood = Mood.FLEE  # brings up the longest hint
        draw_game(game, batch, 1.0, view_w, Style(hints=True))
        hud = batch.active[batch.hud_start :]
        assert abs(hud["pos"][:, 0]).max() <= view_w
        start = batch.count
        menu.show_only(screen)
        draw_menu(menu, batch, view_w)
        assert batch.count < 8192 * 0.7
        drawn = batch.active[start:]
        text = drawn[drawn["kind"] == Shape.BEAM]
        assert abs(text["pos"][:, 0]).max() < view_w - 10 and abs(text["pos"][:, 1]).max() < 530, (
            screen
        )


# Full screen


def test_full_screen_is_a_saved_setting(menu, tmp_path):
    assert not menu.settings.full_screen
    choose(menu, "SETTINGS")
    choose(menu, "FULL SCREEN")
    assert menu.settings.full_screen and menu.changed
    menu.settings.save(tmp_path)
    assert Settings.load(tmp_path).full_screen
    assert not menu.settings.bind_key("fire", "F11")


def test_full_screen_uses_the_monitor_showing_most_of_the_window():
    left, right = (0, 0, 1920, 1080), (1920, 0, 2560, 1440)
    window = (1800, 100, 1280, 720)
    assert overlap(window, right) > overlap(window, left) > 0
    assert overlap((-900, 0, 800, 600), left) == 0


@pytest.mark.parametrize(
    "platform, env, expected",
    [
        ("linux", {"DISPLAY": ":0", "XDG_SESSION_TYPE": "wayland"}, "x11"),
        ("linux", {"XDG_SESSION_TYPE": "wayland"}, None),  # X11 is not available
        ("linux", {"DISPLAY": ":0", "PYGLFW_LIBRARY_VARIANT": "wayland"}, "wayland"),
        ("darwin", {"DISPLAY": ":0"}, None),
    ],
)
def test_linux_prefers_x11_unless_told_otherwise(platform, env, expected):
    choose_window_system(platform, env)
    assert env.get("PYGLFW_LIBRARY_VARIANT") == expected


# Gamepad, through a stand-in for the hardware


def test_gamepad_steers_menus_and_flight():
    state = SimpleNamespace(buttons=[0] * 15, axes=[0.0, 0.0, 0.0, 0.0, -1.0, -1.0])
    pad = Gamepad(read=lambda: state, guid=lambda: "")
    pad.poll()
    assert not pad.moves and not pad.sample().fire
    state.axes[glfw.GAMEPAD_AXIS_LEFT_Y] = 1.0  # stick pulled down
    pad.poll()
    assert pad.moves == ["down"]
    pad.poll()
    assert not pad.moves  # one push moves one row
    assert pad.sample().y == -1
    state.buttons[glfw.GAMEPAD_BUTTON_A] = 1
    pad.poll()
    assert pad.pressed == {glfw.GAMEPAD_BUTTON_A} and pad.sample().fire
    pad.read = lambda: None  # unplugged
    pad.poll()
    assert pad.sample().y == 0 and not pad.sample().fire


def test_button_names_match_the_connected_gamepad(menu):
    state = SimpleNamespace(buttons=[0] * 15, axes=[0.0, 0.0, 0.0, 0.0, -1.0, -1.0])
    guids = {
        "030000004c050000c405000000010000": PLAYSTATION_NAMES,  # DualShock 4
        "030000005e0400008e02000000000000": BUTTON_NAMES,  # Xbox 360
        "": BUTTON_NAMES,
    }
    for guid, names in guids.items():
        pad = Gamepad(read=lambda: state, guid=lambda guid=guid: guid)
        pad.poll()
        assert pad.names == names
        pad.read = lambda: None  # unplugged
        pad.poll()
        assert pad.names == BUTTON_NAMES
    menu.open("controls")
    assert menu.rows()[ACTIONS.index("fire")].value.endswith("+ A")
    menu.button_names = PLAYSTATION_NAMES
    values = [menu.rows()[ACTIONS.index(a)].value for a in ("fire", "flare", "slip", "pause")]
    assert [v.split(" + ")[1] for v in values] == ["CROSS", "CIRCLE", "SQUARE", "OPTIONS"]


# Difficulty, hints and accessibility


def test_difficulties_are_ordered():
    for wave in (1, 5, 20):
        easy, middle, hard = (rules.wave_plan(wave, name) for name in rules.DIFFICULTIES)
        assert easy.pace < middle.pace < hard.pace
        assert easy.interval > middle.interval > hard.interval
        assert 1 < easy.at_once < middle.at_once < hard.at_once
    assert Game(difficulty="gentle").lives > Game().lives


def test_hints_follow_the_rescue():
    game = Game()
    game.siphons.clear()
    assert current_hint(game) == ""
    game.lanterns[3].drained = True
    assert "DRAINING" in current_hint(game)
    game.siphons.append(Siphon(0, 0, mood=Mood.FLEE))
    assert "STOLEN" in current_hint(game)
    game.embers.append(Ember(0, 0))
    assert "CATCH" in current_hint(game)
    game.embers[0].carried = True
    assert "LANTERN" in current_hint(game)
    game.wave = 3
    assert current_hint(game) == ""


def test_calm_effects_remove_blinking():
    game = Game()
    game.siphons.clear()
    game.embers.append(Ember(game.player.x + 100, 0, life=2.0))
    game.lanterns[2].drained = True
    game.shield = 0.5

    def counts(calm):
        seen = set()
        for tick in range(60):
            game.tick = tick
            game.shield = 0.55 - tick * 0.005
            batch = ShapeBatch()
            draw_game(game, batch, 1.0, style=Style(calm=calm))
            panels = batch.active[batch.active["kind"] == Shape.PANEL]
            seen.add((batch.count, panels["color"].tobytes()))
        return len(seen)

    assert counts(calm=False) > 1
    # The scanner scrolls with the courier, which is still, so nothing at all may change.
    assert counts(calm=True) == 1


def test_markers_tell_threats_from_embers_without_colour():
    game = Game()
    game.siphons = [Siphon(500.0, 0.0), Siphon(900.0, 0.0, mood=Mood.FLEE)]
    game.shield = 0

    def rings(markers):
        batch = ShapeBatch()
        draw_game(game, batch, 1.0, style=Style(markers=markers))
        return int((batch.active["kind"] == Shape.RING).sum())

    assert rings(True) - rings(False) == 3
