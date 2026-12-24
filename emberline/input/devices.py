"""Keyboard and gamepad, combined into flight controls."""

from dataclasses import astuple

import glfw

from ..sim.player import Controls

ACTIONS = ("left", "right", "up", "down", "fire", "flare", "slip", "pause")
DEFAULT_KEYS = {
    "left": ["arrowleft", "a"],
    "right": ["arrowright", "d"],
    "up": ["arrowup", "w"],
    "down": ["arrowdown", "s"],
    "fire": [" ", "j"],
    "flare": ["k", "f"],
    "slip": ["l", "e", "shift"],
    "pause": ["p"],
}
DEFAULT_BUTTONS = {
    "fire": glfw.GAMEPAD_BUTTON_A,
    "flare": glfw.GAMEPAD_BUTTON_B,
    "slip": glfw.GAMEPAD_BUTTON_X,
    "pause": glfw.GAMEPAD_BUTTON_START,
}
RESERVED_KEYS = {"escape", "enter", "m", "f11"}  # always mean the same thing
DEAD_ZONE = 0.22

KEY_NAMES = {
    " ": "SPACE", "arrowleft": "LEFT ARROW", "arrowright": "RIGHT ARROW", "arrowup": "UP ARROW",
    "arrowdown": "DOWN ARROW", ",": "COMMA", ";": "SEMICOLON", "'": "QUOTE", "[": "LEFT BRACKET",
    "]": "RIGHT BRACKET", "\\": "BACKSLASH", "`": "BACKTICK", "=": "EQUALS",
}  # fmt: skip
BUTTON_NAMES = (
    "A", "B", "X", "Y", "LB", "RB", "BACK", "START", "GUIDE", "L STICK", "R STICK",
    "PAD UP", "PAD RIGHT", "PAD DOWN", "PAD LEFT",
)  # fmt: skip
PLAYSTATION_NAMES = (
    "CROSS", "CIRCLE", "SQUARE", "TRIANGLE", "L1", "R1", "SHARE", "OPTIONS", "PS", "L3", "R3",
    "PAD UP", "PAD RIGHT", "PAD DOWN", "PAD LEFT",
)  # fmt: skip
SONY = "4c05"  # vendor 0x054C, as written in a joystick GUID


def key_name(key: str) -> str:
    return KEY_NAMES.get(key, key.upper())


class Keyboard:
    """The most recently pressed of two opposing keys wins."""

    def __init__(self, bindings: dict[str, list[str]] | None = None):
        self.held: list[str] = []  # key names, oldest first
        self.tapped: list[str] = []  # pressed since the last sample, even if already released
        self.rebind(bindings or DEFAULT_KEYS)

    def rebind(self, bindings: dict[str, list[str]]) -> None:
        self.actions = {key: action for action, keys in bindings.items() for key in keys}
        self.clear()

    def clear(self) -> None:
        self.held.clear()
        self.tapped.clear()

    def press(self, key: str) -> None:
        key = key.lower()
        if key in self.actions and key not in self.held:
            self.held.append(key)
            self.tapped.append(key)

    def release(self, key: str) -> None:
        key = key.lower()
        if key in self.held:
            self.held.remove(key)

    def sample(self) -> Controls:
        keys = self.held + [k for k in self.tapped if k not in self.held]
        active = [self.actions[k] for k in keys]
        self.tapped.clear()
        x, y = _axis(active, "left", "right"), _axis(active, "down", "up")
        return Controls(x, y, "fire" in active, "flare" in active, "slip" in active)


def _axis(active: list[str], negative: str, positive: str) -> float:
    for action in reversed(active):
        if action == positive:
            return 1.0
        if action == negative:
            return -1.0
    return 0.0


def shape_stick(value: float) -> float:
    """Ignore stick drift, then ramp smoothly from the edge of the dead zone."""
    size = min((abs(value) - DEAD_ZONE) / (0.95 - DEAD_ZONE), 1.0)
    return 0.0 if size <= 0 else (size if value > 0 else -size)


def _read_pad():
    if not glfw.joystick_present(glfw.JOYSTICK_1) or not glfw.joystick_is_gamepad(glfw.JOYSTICK_1):
        return None
    return glfw.get_gamepad_state(glfw.JOYSTICK_1) or None


def _read_guid() -> str:
    guid = glfw.get_joystick_guid(glfw.JOYSTICK_1) or b""
    return guid.decode() if isinstance(guid, bytes) else guid


def button_names(guid: str) -> tuple[str, ...]:
    """What the buttons are called on the controller with this GUID."""
    return PLAYSTATION_NAMES if guid[8:12].lower() == SONY else BUTTON_NAMES


class Gamepad:
    def __init__(self, bindings: dict[str, int] | None = None, read=_read_pad, guid=_read_guid):
        self.bindings = bindings or DEFAULT_BUTTONS
        self.read, self.guid = read, guid
        self.names = BUTTON_NAMES
        self.state = None
        self.down: set[int] = set()
        self.pressed: set[int] = set()  # newly pressed at the last poll
        self.moves: list[str] = []  # menu directions newly pushed at the last poll
        self.leaning: set[str] = set()

    def poll(self) -> None:
        """Call once per frame."""
        self.state = self.read()
        self.names = button_names(self.guid()) if self.state else BUTTON_NAMES
        down = {i for i, on in enumerate(self.state.buttons) if on} if self.state else set()
        self.pressed, self.down = down - self.down, down
        x, y = self._direction() if self.state else (0.0, 0.0)
        leaning = {
            name
            for name, on in (
                ("left", x < -0.6), ("right", x > 0.6), ("down", y < -0.6), ("up", y > 0.6),
            )
            if on
        }  # fmt: skip
        self.moves, self.leaning = sorted(leaning - self.leaning), leaning

    def _direction(self) -> tuple[float, float]:
        button, axes = self.state.buttons, self.state.axes
        pad_x = button[glfw.GAMEPAD_BUTTON_DPAD_RIGHT] - button[glfw.GAMEPAD_BUTTON_DPAD_LEFT]
        pad_y = button[glfw.GAMEPAD_BUTTON_DPAD_UP] - button[glfw.GAMEPAD_BUTTON_DPAD_DOWN]
        return (
            float(pad_x) or shape_stick(axes[glfw.GAMEPAD_AXIS_LEFT_X]),
            float(pad_y) or shape_stick(-axes[glfw.GAMEPAD_AXIS_LEFT_Y]),
        )

    def sample(self) -> Controls:
        if not self.state:
            return Controls()
        x, y = self._direction()
        fire = self.bindings["fire"] in self.down
        fire = fire or self.state.axes[glfw.GAMEPAD_AXIS_RIGHT_TRIGGER] > 0
        return Controls(
            x, y, fire, self.bindings["flare"] in self.down, self.bindings["slip"] in self.down
        )


def combine(first: Controls, second: Controls) -> Controls:
    return Controls(*(a or b for a, b in zip(astuple(first), astuple(second), strict=True)))
