"""Window, main loop and command line."""

import argparse
import logging
from pathlib import Path
from time import perf_counter

import glfw
import numpy as np
import wgpu

from .audio.mixer import Mixer, Output
from .audio.soundscape import Soundscape
from .audio.synth import make_loops, make_sounds
from .fullscreen import FullScreen
from .input.devices import Gamepad, Keyboard, combine
from .render.offscreen import render_image, save_png
from .render.renderer import VIEW_HEIGHT, Renderer, request_device
from .render.shapes import ShapeBatch
from .render.sparks import Sparks
from .render.view import Style, draw_game
from .settings import Scores, Settings, data_folder
from .sim.autopilot import autopilot
from .sim.clock import FixedClock
from .sim.game import LANTERNS, Game
from .sim.player import Controls
from .ui.draw import draw_menu
from .ui.menu import Menu

log = logging.getLogger("emberline")
MAX_REBUILDS = 3  # consecutive failures before giving up
OVER_DELAY = 1.5  # seconds between the last life and the menu
MENU_GUARD = 0.5  # seconds before that menu accepts input, in case fire is being mashed
DEMO_RESTART = 5.0
MENU_KEYS = {
    "arrowup": "up", "w": "up", "arrowdown": "down", "s": "down", "arrowleft": "left",
    "a": "left", "arrowright": "right", "d": "right", "enter": "confirm", " ": "confirm",
    "escape": "back", "backspace": "back",
}  # fmt: skip


class App:
    """Three situations: flying, flying with a menu open (frozen), or the title over a demo."""

    def __init__(
        self,
        demo: bool = False,
        vsync: bool = True,
        seconds: float | None = None,
        sound: bool = True,
    ):
        from rendercanvas.glfw import RenderCanvas, loop

        self.loop = loop
        self.canvas = RenderCanvas(
            size=(1280, 720),
            title="Emberline",
            update_mode="continuous",
            max_fps=1000,
            vsync=vsync,
        )
        self.full_screen = FullScreen(self.canvas._window)
        self.context = self.canvas.get_context("wgpu")
        self.folder = data_folder()
        self.settings = Settings.load(self.folder)
        self.scores = Scores(self.folder)
        self.menu = Menu(self.settings, self.scores)
        self.keyboard = Keyboard(self.settings.keys)
        self.gamepad = Gamepad(self.settings.buttons)
        self.demo = demo  # play by itself, without menus
        self.muted = False

        self.output: Output | None = None
        self.mixer = Mixer(make_sounds(), make_loops())
        if sound:
            self.output = Output(self.mixer)

        self.batch = ShapeBatch(8192)
        self.clock = FixedClock()
        self.runs = 0
        self.playing = False  # a person's run, as opposed to a demo
        self._new_game()
        if demo:
            self.menu.stack.clear()

        self.seconds = seconds
        self.failures = 0
        self.rebuilds = 0
        self.error: Exception | None = None
        self.frame_times: list[float] = []  # seconds between frames, since the last title update
        self.all_frames: list[float] = []  # kept only for timed runs
        self.focused = False
        self._build_gpu()
        self._apply_settings()
        self.canvas.add_event_handler(self._on_key, "key_down")
        self.canvas.add_event_handler(lambda e: self.keyboard.release(e["key"]), "key_up")
        self.canvas.request_draw(self._frame)
        self.started = self.last = perf_counter()

    # Runs

    def _new_game(self) -> None:
        """Begin again on the same seabed, so the GPU copy of it stays valid."""
        self.runs += 1
        difficulty = self.settings.difficulty if self.playing else "standard"
        wave = self.settings.reached if self.playing and self.settings.resume else 1
        self.game = Game(spawn_seed=self.runs, difficulty=difficulty, start_wave=wave)
        self.sparks = Sparks(0.4 if self.settings.calm else 1.0)
        self.sound = Soundscape(self.mixer)
        self.over_time = 0.0
        self.keyboard.clear()

    def _do(self, result: str | None) -> None:
        """Carry out what the menu asked for."""
        if result == "start":
            self.playing = True
            self._new_game()
        elif result == "title":
            self.playing = False
            self._new_game()
            self.menu.show_only("title")
        elif result == "quit":
            self.canvas.close()
        if self.menu.changed:
            self.menu.changed = False
            self._apply_settings()
            self.settings.save(self.folder)
        if not self.menu.stack:
            self.keyboard.clear()

    def _apply_settings(self) -> None:
        s = self.settings
        self.mixer.volume = 0.0 if self.muted else s.volume / 10
        self.keyboard.rebind(s.keys)
        self.gamepad.bindings = s.buttons
        self.sparks.amount = 0.4 if s.calm else 1.0
        self.renderer.set_bloom(s.glow / 10)
        if self.full_screen.set(s.full_screen):
            self.focused = False  # focus may flicker during the change, which should not pause

    # Input

    def _on_key(self, event: dict) -> None:
        key = event["key"].lower()
        if self.menu.capturing:
            self.menu.capture_key(key)
            self._do(None)
        elif key == "f11":
            self.full_screen.asked = self.full_screen.on
            self.settings.full_screen = not self.full_screen.on
            self.menu.changed = True
            self._do(None)
        elif key == "m":
            self.muted = not self.muted
            self._apply_settings()
        elif self.menu.stack:
            if key in MENU_KEYS:
                self._menu_press(MENU_KEYS[key])
        elif self.demo:
            if key == "escape":
                self.canvas.close()
        elif key == "escape" or key in self.settings.keys["pause"]:
            self._pause()
        else:
            self.keyboard.press(key)

    def _menu_press(self, action: str) -> None:
        if self.menu.screen == "over" and self.over_time < OVER_DELAY + MENU_GUARD:
            return
        self._do(self.menu.press(action))

    def _pause(self) -> None:
        if self.playing and not self.menu.stack and not self.game.over:
            self.menu.open("pause")

    def _poll_gamepad(self) -> None:
        pad = self.gamepad
        pad.poll()
        self.menu.button_names = pad.names
        if self.menu.capturing:
            for button in sorted(pad.pressed)[:1]:
                self.menu.capture_button(button)
                self._do(None)
        elif self.menu.stack:
            for move in pad.moves:
                self._menu_press(move)
            if glfw.GAMEPAD_BUTTON_A in pad.pressed:
                self._menu_press("confirm")
            elif glfw.GAMEPAD_BUTTON_B in pad.pressed:
                self._menu_press("back")
        elif pad.bindings["pause"] in pad.pressed:
            self._pause()

    def _check_focus(self) -> None:
        """Pause when the player switches to another window."""
        window = getattr(self.canvas, "_window", None)
        focused = bool(window and glfw.get_window_attrib(window, glfw.FOCUSED))
        if self.focused and not focused:
            self._pause()
        self.focused = focused

    def _controls(self) -> Controls:
        if not self.playing:
            return autopilot(self.game)
        controls = combine(self.keyboard.sample(), self.gamepad.sample())
        if self.settings.auto_fire:
            controls = combine(controls, Controls(fire=True))
        return controls

    # Frames

    def _build_gpu(self) -> None:
        self.device = request_device()
        target_format = self.context.get_preferred_format(self.device.adapter)
        self.context.configure(device=self.device, format=target_format)
        heights, capacity = self.game.terrain.heights, len(self.batch.data)
        glow = self.settings.glow / 10
        self.renderer = Renderer(self.device, target_format, heights, capacity, glow)

    def _frame(self) -> None:
        now = perf_counter()
        elapsed, self.last = now - self.last, now
        self._record(elapsed)
        self._poll_gamepad()
        if self.canvas.get_closed():  # quit with the gamepad
            return
        self._check_focus()

        frozen = bool(self.menu.stack) and self.playing and not self.game.over
        speed = self.settings.speed / 100 if self.playing else 1.0
        steps = self.clock.advance(0.0 if frozen else elapsed * speed)
        for _ in range(steps):
            self._step()
        on_title = not self.playing and not self.demo
        self.sound.update(self.game, frozen, on_title)

        width, height = self.canvas.get_physical_size()
        view_w = VIEW_HEIGHT / 2 * width / max(height, 1)
        s = self.settings
        hints = s.hints and self.playing and not self.menu.stack
        style = Style(calm=s.calm, markers=s.markers, hints=hints, hud=not on_title)
        view = draw_game(self.game, self.batch, self.clock.alpha, view_w, style)
        draw_menu(self.menu, self.batch, view_w)

        try:
            time = self.game.time + self.clock.accumulator
            self.renderer.check_device()
            texture = self.context.get_current_texture()
            self.renderer.draw(texture, self.batch, time, view, self.sparks)
            self.failures = 0
        except (wgpu.GPUError, RuntimeError) as error:
            self._recover(error)

        if self.seconds is not None and now - self.started >= self.seconds:
            self.canvas.close()

    def _step(self) -> None:
        wave = self.game.wave
        self.game.step(self._controls())
        if self.playing and self.game.wave > wave:  # saved now, in case the player quits mid-run
            self.settings.reached = self.game.wave
            self.settings.save(self.folder)
        self.sparks.step(self.game)
        if self.playing or self.demo:
            self.sound.step(self.game)
        if not self.game.over:
            return
        before = self.over_time
        self.over_time += self.clock.step
        if not self.playing:
            if self.over_time > DEMO_RESTART:
                self._new_game()
        elif before <= OVER_DELAY < self.over_time:
            game = self.game
            self.menu.place, self.menu.ranked = None, game.start_wave == 1
            if self.menu.ranked:
                self.menu.place = self.scores.add(
                    game.difficulty, game.score, game.wave, self.settings.speed
                )
            self.menu.show_only("over")

    def _recover(self, error: Exception) -> None:
        """Rebuild all GPU state. The simulation lives on the CPU, so nothing is lost."""
        self.failures += 1
        if self.failures > MAX_REBUILDS:
            self.error = error
            self.canvas.close()
            return
        log.warning("GPU error, rebuilding: %s", error)
        try:
            self._build_gpu()
            self.rebuilds += 1
        except (wgpu.GPUError, RuntimeError) as rebuild_error:
            log.warning("rebuild failed: %s", rebuild_error)

    def _record(self, elapsed: float) -> None:
        self.frame_times.append(elapsed)
        if self.seconds is not None:
            self.all_frames.append(elapsed)
        total = sum(self.frame_times)
        if total >= 0.5:
            rate = f"{len(self.frame_times) / total:.0f} fps"
            self.canvas.set_title(f"Emberline | {self._status()} | {rate}")
            self.frame_times.clear()

    def _status(self) -> str:
        if not self.playing:
            return "demo" if self.demo else "title"
        if self.game.over:
            return "run over"
        if self.menu.stack:
            return "paused"
        lit = sum(lamp.lit for lamp in self.game.lanterns)
        return f"{lit} of {LANTERNS} lanterns lit"

    def run(self) -> None:
        try:
            self.loop.run()
        finally:
            if self.output:
                self.output.close()
        if self.error is not None:
            raise SystemExit(f"Emberline stopped after repeated GPU errors: {self.error}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="emberline")
    parser.add_argument("--demo", action="store_true", help="let the computer play")
    parser.add_argument("--silent", action="store_true", help="run without sound")
    parser.add_argument("--no-vsync", action="store_true", help="run as fast as possible")
    parser.add_argument("--seconds", type=float, help="close after this long and print timings")
    parser.add_argument("--screenshot", type=Path, help="save one PNG without opening a window")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)

    if args.screenshot:
        game, sparks, batch = Game(), Sparks(), ShapeBatch()
        for _ in range(600):
            game.step(autopilot(game))
            sparks.step(game)
        view = draw_game(game, batch, 1.0)
        image = render_image(
            request_device(), batch, 1280, 720, game.time, view, game.terrain.heights, sparks, 1.0
        )
        save_png(args.screenshot, image)
        return

    app = App(args.demo, not args.no_vsync, args.seconds, not args.silent)
    app.run()
    if len(app.all_frames) > 10:
        ms = np.array(app.all_frames[10:]) * 1000  # skip start-up
        print(
            f"{len(ms)} frames: mean {ms.mean():.2f} ms, "
            f"p99 {np.percentile(ms, 99):.2f} ms, max {ms.max():.2f} ms"
        )


if __name__ == "__main__":
    main()
