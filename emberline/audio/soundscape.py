"""Decides what the game sounds like. The lanterns hum a chord that thins as they go dark."""

from math import exp, sin

import numpy as np

from ..sim.entities import Event
from ..sim.game import LANTERNS, Game
from ..sim.world import delta, wrap
from .mixer import Mixer
from .synth import LAYERS

SOUNDS = {event: event.name.lower() for event in Event if event is not Event.FIRE}
# These matter wherever they happen, so distance does not quieten them.
EVERYWHERE = {Event.STOLEN, Event.LOST, Event.BLACKOUT, Event.WAVE_HELD, Event.EXTRA_LIFE}
MIN_GAP = 3  # steps before the same sound may play again


class Soundscape:
    def __init__(self, mixer: Mixer):
        self.mixer = mixer
        self.last_played: dict[str, int] = {}
        self.shots = 0

    def step(self, game: Game) -> None:
        """Play the sounds for one simulation step."""
        middle = wrap(game.player.x + game.camera.offset)
        for event, x, _ in game.events:
            if event is Event.FIRE:
                name = f"fire{self.shots % 3}"
                self.shots += 1
            else:
                name = SOUNDS[event]
            since = game.tick - self.last_played.get(name, -99)
            if 0 <= since < MIN_GAP:
                continue
            self.last_played[name] = game.tick
            away = delta(middle, x)
            loud = 1.0 if event in EVERYWHERE else 1 / (1 + (away / 1500) ** 2)
            self.mixer.play(name, float(loud), float(away) / 1600)

    def update(self, game: Game, paused: bool, title: bool = False) -> None:
        """Set the continuous layers, once per frame. The title has only lanterns and water."""
        gains = np.zeros((LANTERNS + len(LAYERS), 2))
        if not paused:
            middle = wrap(game.player.x + game.camera.offset)
            for i, lamp in enumerate(game.lanterns):
                away = delta(middle, lamp.x)
                level = 0.030 * lamp.light * (0.45 + 0.55 * exp(-((away / 2600) ** 2)))
                if lamp.drained:
                    level *= 1.5 + 0.9 * sin(game.time * 26)  # an anxious flutter
                pan = max(-0.8, min(0.8, away / 4000))
                gains[i] = level * (1 - pan), level * (1 + pan)
            tow = game.undertow.power if game.undertow else 0.0
            engine = 0.02 + 0.10 * game.player.thrust if game.flying else 0.0
            if title:
                tow = engine = 0.0
            gains[LANTERNS:] = [[engine], [0.05], [0.4 * tow], [0.10 * game.darkness]]
        self.mixer.set_gains(gains)
