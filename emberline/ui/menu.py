"""Menu logic. It knows nothing about windows or drawing."""

from collections.abc import Callable
from typing import NamedTuple

from ..input.devices import ACTIONS, BUTTON_NAMES, key_name
from ..settings import RANGES, Scores, Settings
from ..sim.rules import DIFFICULTIES

ACTION_NAMES = {
    "left": "FLY LEFT", "right": "FLY RIGHT", "up": "CLIMB", "down": "DIVE",
    "fire": "FIRE", "flare": "FLARE", "slip": "SLIPSTREAM", "pause": "PAUSE",
}  # fmt: skip
TITLES = {
    "title": "EMBERLINE", "pause": "PAUSED", "settings": "SETTINGS", "controls": "CONTROLS",
    "scores": "BEST RUNS", "help": "HOW TO PLAY", "briefing": "HOW TO PLAY", "over": "",
}  # fmt: skip


class Row(NamedTuple):
    label: str
    value: str = ""
    choose: Callable | None = None
    adjust: Callable | None = None  # called with -1 or 1


class Menu:
    """A stack of screens. Empty means the player is flying.

    `press` returns "start", "title" or "quit" when the app has something to do.
    """

    def __init__(self, settings: Settings, scores: Scores):
        self.settings, self.scores = settings, scores
        self.stack = ["title"]
        self.cursors = {"title": 0}
        self.button_names = BUTTON_NAMES  # as printed on the connected gamepad
        self.capturing: str | None = None  # the action waiting for a new key
        self.notice = ""
        self.changed = False  # set when settings need saving
        self.place: int | None = None  # where the last run came in the table
        self.ranked = True  # whether the last run could enter the table
        self.result: str | None = None

    @property
    def screen(self) -> str | None:
        return self.stack[-1] if self.stack else None

    @property
    def cursor(self) -> int:
        return self.cursors.get(self.screen, 0)

    def open(self, screen: str) -> None:
        self.stack.append(screen)
        self.cursors[screen] = 0
        self.notice = ""

    def show_only(self, screen: str) -> None:
        self.stack.clear()
        self.capturing = None
        self.open(screen)

    def back(self) -> None:
        self.notice = ""
        if self.screen in ("title", "over"):
            return
        self.stack.pop()

    def press(self, action: str) -> str | None:
        """Handle up, down, left, right, confirm or back."""
        if not self.stack or self.capturing:
            return None
        self.result = None
        rows = self.rows()
        row = rows[self.cursor]
        if action in ("up", "down"):
            step = 1 if action == "down" else -1
            self.cursors[self.screen] = (self.cursor + step) % len(rows)
            self.notice = ""
        elif action in ("left", "right") and row.adjust:
            row.adjust(1 if action == "right" else -1)
        elif action == "confirm":
            if row.choose:
                row.choose()
            elif row.adjust:
                row.adjust(1)
        elif action == "back":
            self.back()
        return self.result

    def capture_key(self, key: str) -> None:
        if key.lower() == "escape":
            self.capturing = None
        elif self.settings.bind_key(self.capturing, key):
            self.capturing, self.changed, self.notice = None, True, ""
        else:
            self.notice = f"{key_name(key.lower())} IS RESERVED - TRY ANOTHER"

    def capture_button(self, button: int) -> None:
        if self.settings.bind_button(self.capturing, button):
            self.capturing, self.changed, self.notice = None, True, ""
        else:
            self.notice = "STEER WITH THE STICK OR PAD"

    # Screens

    def rows(self) -> list[Row]:
        return getattr(self, f"_{self.screen}_rows")()

    def _go(self, screen: str) -> Callable:
        return lambda: self.open(screen)

    def _finish(self, result: str) -> Callable:
        def finish() -> None:
            self.result = result
            if result == "start":
                self.stack.clear()

        return finish

    def _play(self) -> None:
        if self.settings.briefed:
            self._finish("start")()
        else:
            self.open("briefing")

    def _begin(self) -> None:
        self.settings.briefed = self.changed = True
        self._finish("start")()

    def _title_rows(self) -> list[Row]:
        s = self.settings
        play = f"PLAY FROM WAVE {s.reached}" if s.resume and s.reached > 1 else "PLAY"
        return [
            Row(play, choose=self._play),
            self._difficulty_row(),
            Row("BEST RUNS", choose=self._go("scores")),
            Row("HOW TO PLAY", choose=self._go("help")),
            Row("SETTINGS", choose=self._go("settings")),
            Row("QUIT", choose=self._finish("quit")),
        ]

    def _pause_rows(self) -> list[Row]:
        return [
            Row("RESUME", choose=self.back),
            Row("SETTINGS", choose=self._go("settings")),
            Row("HOW TO PLAY", choose=self._go("help")),
            Row("END THIS RUN", choose=self._finish("title")),
        ]

    def _over_rows(self) -> list[Row]:
        return [
            Row("FLY AGAIN", choose=self._finish("start")),
            self._difficulty_row(),
            Row("BEST RUNS", choose=self._go("scores")),
            Row("TITLE", choose=self._finish("title")),
        ]

    def _back_row(self) -> list[Row]:
        return [Row("BACK", choose=self.back)]

    _help_rows = _back_row
    _scores_rows = _back_row

    def _briefing_rows(self) -> list[Row]:
        return [Row("BEGIN", choose=self._begin)]

    def _settings_rows(self) -> list[Row]:
        s = self.settings
        start = f"LAST WAVE {s.reached}" if s.resume else "WAVE 1"
        return [
            Row("VOLUME", str(s.volume), adjust=self._slide("volume", 1)),
            Row("GLOW", str(s.glow), adjust=self._slide("glow", 1)),
            Row("GAME SPEED", f"{s.speed}%", adjust=self._slide("speed", 10)),
            Row("CALM EFFECTS", _on(s.calm), adjust=self._flip("calm")),
            Row("THREAT MARKERS", _on(s.markers), adjust=self._flip("markers")),
            Row("AUTOMATIC FIRE", _on(s.auto_fire), adjust=self._flip("auto_fire")),
            Row("HINTS", _on(s.hints), adjust=self._flip("hints")),
            Row("START FROM", start, adjust=self._flip("resume")),
            Row("FULL SCREEN", _on(s.full_screen), adjust=self._flip("full_screen")),
            Row("CONTROLS", choose=self._go("controls")),
            Row("BACK", choose=self.back),
        ]

    def _controls_rows(self) -> list[Row]:
        rows = []
        for action in ACTIONS:
            value = " / ".join(key_name(k) for k in self.settings.keys[action])
            if action in self.settings.buttons:
                value += f" + {self.button_names[self.settings.buttons[action]]}"
            if action == self.capturing:
                value = "PRESS A KEY"
            rows.append(Row(ACTION_NAMES[action], value, choose=self._capture(action)))
        return [*rows, Row("RESET CONTROLS", choose=self._reset), Row("BACK", choose=self.back)]

    def _capture(self, action: str) -> Callable:
        def capture() -> None:
            self.capturing, self.notice = action, ""

        return capture

    def _reset(self) -> None:
        self.settings.reset_controls()
        self.changed, self.notice = True, "CONTROLS RESET"

    def _difficulty_row(self) -> Row:
        names = list(DIFFICULTIES)

        def adjust(step: int) -> None:
            at = names.index(self.settings.difficulty) + step
            self.settings.difficulty = names[at % len(names)]
            self.changed = True

        return Row("DIFFICULTY", self.settings.difficulty.upper(), adjust=adjust)

    def _slide(self, name: str, size: int) -> Callable:
        def slide(step: int) -> None:
            low, high = RANGES[name]
            value = getattr(self.settings, name) + step * size
            setattr(self.settings, name, max(low, min(high, value)))
            self.changed = True

        return slide

    def _flip(self, name: str) -> Callable:
        def flip(_step: int) -> None:
            setattr(self.settings, name, not getattr(self.settings, name))
            self.changed = True

        return flip


def _on(value: bool) -> str:
    return "ON" if value else "OFF"
