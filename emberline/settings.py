"""Player settings and best scores, kept as small JSON files in the user's own folder."""

import json
import logging
import os
import sys
from copy import deepcopy
from dataclasses import asdict, dataclass, field, fields
from datetime import date
from pathlib import Path

from .input.devices import ACTIONS, DEFAULT_BUTTONS, DEFAULT_KEYS, RESERVED_KEYS
from .sim.rules import DIFFICULTIES

log = logging.getLogger("emberline")
KEEP_SCORES = 8
RANGES = {"volume": (0, 10), "glow": (0, 10), "speed": (50, 100), "reached": (1, 999)}


def data_folder() -> Path:
    """Set EMBERLINE_HOME to keep the files somewhere else."""
    if home := os.environ.get("EMBERLINE_HOME"):
        return Path(home)
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/Emberline"
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home())) / "Emberline"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "emberline"


def _read(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        log.warning("ignoring unreadable %s: %s", path.name, error)
        return None


def _write(path: Path, data) -> None:
    """Write to one side and swap in, so a crash cannot leave half a file."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        spare = path.with_suffix(".tmp")
        spare.write_text(json.dumps(data, indent=2), encoding="utf-8")
        spare.replace(path)
    except OSError as error:
        log.warning("could not save %s: %s", path.name, error)


@dataclass
class Settings:
    difficulty: str = "standard"
    volume: int = 8
    glow: int = 10
    speed: int = 100  # percent
    calm: bool = False  # no blinking, gentler flashes, fewer sparks
    markers: bool = False  # rings around threats, so colour is not needed
    auto_fire: bool = False
    hints: bool = True
    resume: bool = False  # start runs from the last wave reached, not wave 1
    reached: int = 1
    full_screen: bool = False
    briefed: bool = False  # has seen how to play
    keys: dict = field(default_factory=lambda: deepcopy(DEFAULT_KEYS))
    buttons: dict = field(default_factory=lambda: dict(DEFAULT_BUTTONS))

    @classmethod
    def load(cls, folder: Path) -> "Settings":
        """Read saved settings, using the default for anything missing or damaged."""
        settings, saved = cls(), _read(folder / "settings.json")
        if not isinstance(saved, dict):
            return settings
        for f in fields(cls):
            value = saved.get(f.name)
            if f.name in RANGES and type(value) is int:
                low, high = RANGES[f.name]
                setattr(settings, f.name, max(low, min(high, value)))
            elif isinstance(getattr(settings, f.name), bool) and type(value) is bool:
                setattr(settings, f.name, value)
        if saved.get("difficulty") in DIFFICULTIES:
            settings.difficulty = saved["difficulty"]
        if _valid_keys(saved.get("keys")):
            settings.keys = saved["keys"]
        buttons = saved.get("buttons")
        if (
            isinstance(buttons, dict)
            and set(buttons) == set(DEFAULT_BUTTONS)
            and all(type(b) is int and 0 <= b < 15 for b in buttons.values())
        ):
            settings.buttons = buttons
        return settings

    def save(self, folder: Path) -> None:
        _write(folder / "settings.json", asdict(self))

    def bind_key(self, action: str, key: str) -> bool:
        """Make this the action's only key. If another action needed it, the two swap."""
        key = key.lower()
        if key in RESERVED_KEYS:
            return False
        old = self.keys[action]
        for other, keys in self.keys.items():
            if other != action and key in keys:
                keys.remove(key)
                if not keys:
                    spare = [k for k in old if k != key]
                    keys.append(spare[0])
        self.keys[action] = [key]
        return True

    def bind_button(self, action: str, button: int) -> bool:
        if action not in self.buttons:
            return False
        for other, used in self.buttons.items():
            if used == button:
                self.buttons[other] = self.buttons[action]
        self.buttons[action] = button
        return True

    def reset_controls(self) -> None:
        self.keys, self.buttons = deepcopy(DEFAULT_KEYS), dict(DEFAULT_BUTTONS)


def _valid_keys(keys) -> bool:
    if not isinstance(keys, dict) or set(keys) != set(ACTIONS):
        return False
    every = [k for group in keys.values() if isinstance(group, list) for k in group]
    return (
        all(isinstance(group, list) and group for group in keys.values())
        and all(isinstance(k, str) and k and k not in RESERVED_KEYS for k in every)
        and len(every) == len(set(every))
    )


@dataclass
class Score:
    score: int
    wave: int
    speed: int = 100
    day: str = ""


class Scores:
    """The best runs at each difficulty."""

    def __init__(self, folder: Path):
        self.path = folder / "scores.json"
        self.tables: dict[str, list[Score]] = {name: [] for name in DIFFICULTIES}
        saved = _read(self.path)
        for name in DIFFICULTIES:
            rows = saved.get(name) if isinstance(saved, dict) else None
            for row in rows if isinstance(rows, list) else []:
                try:
                    entry = Score(
                        int(row["score"]), int(row["wave"]), int(row["speed"]), str(row["day"])[:10]
                    )
                except (KeyError, TypeError, ValueError):
                    continue  # skip only the damaged row
                self.tables[name].append(entry)
            self._trim(name)

    def _trim(self, name: str) -> None:
        self.tables[name].sort(key=lambda s: -s.score)
        del self.tables[name][KEEP_SCORES:]

    def add(self, difficulty: str, score: int, wave: int, speed: int) -> int | None:
        """Save a run and return its place, from 1, if it made the table."""
        if score <= 0:
            return None
        entry = Score(score, wave, speed, date.today().isoformat())
        table = self.tables[difficulty]
        table.append(entry)
        self._trim(difficulty)
        place = next((i for i, s in enumerate(table, 1) if s is entry), None)
        if place:
            _write(self.path, {n: [asdict(s) for s in t] for n, t in self.tables.items()})
        return place
