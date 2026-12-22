"""Mixes one-shot sounds and continuous layers. Has no idea what the game is."""

import logging
from collections import deque

import numpy as np

from .synth import LOOP, RATE

log = logging.getLogger("emberline")
MAX_VOICES = 24
MAX_BLOCK = 8192


class Mixer:
    """`play` and `set_gains` are called by the game, `render` by the audio thread.

    They share only a deque and single attribute assignments, which are safe without a lock.
    """

    def __init__(self, sounds: dict[str, np.ndarray], loops: np.ndarray):
        self.sounds = sounds
        # The start is repeated at the end, so any block is one straight slice.
        self.loops = np.concatenate((loops, loops[:, :MAX_BLOCK]), axis=1)
        self.pending: deque = deque(maxlen=64)
        self.voices: list[list] = []  # [samples, position, left, right]
        self.target = np.zeros((len(loops), 2), np.float32)
        self.gains = self.target.copy()
        self.volume = 0.8
        self.last_volume = 0.8
        self.position = 0

    def play(self, name: str, volume: float = 1.0, pan: float = 0.0) -> None:
        """Pan runs from -1 (left) to 1 (right)."""
        angle = (max(-1.0, min(1.0, pan)) + 1) * np.pi / 4
        left, right = volume * np.cos(angle), volume * np.sin(angle)
        self.pending.append([self.sounds[name], 0, left * 1.414, right * 1.414])

    def set_gains(self, gains: np.ndarray) -> None:
        """Left and right volume for each continuous layer."""
        self.target = np.asarray(gains, np.float32)

    def render(self, frames: int) -> np.ndarray:
        """The next `frames` stereo samples, as (frames, 2)."""
        if frames > MAX_BLOCK:
            half = MAX_BLOCK
            return np.concatenate((self.render(half), self.render(frames - half)))
        ramp = np.linspace(0, 1, frames, endpoint=False, dtype=np.float32)
        target = self.target
        layers = self.loops[:, self.position : self.position + frames]
        self.position = (self.position + frames) % LOOP
        before, after = self.gains.T @ layers, target.T @ layers
        out = before + (after - before) * ramp  # glide between volumes, so they never click
        self.gains = target

        while self.pending:
            self.voices.append(self.pending.popleft())
        del self.voices[:-MAX_VOICES]
        for voice in self.voices:
            samples, at, left, right = voice
            part = samples[at : at + frames]
            out[0, : len(part)] += part * left
            out[1, : len(part)] += part * right
            voice[1] = at + frames
        self.voices = [v for v in self.voices if v[1] < len(v[0])]

        volume = self.volume
        out *= self.last_volume + (volume - self.last_volume) * ramp
        self.last_volume = volume
        return np.tanh(out).T  # rounds off peaks instead of clipping them


class Output:
    """Sends a mixer to the speakers. If that fails, the game simply runs silently."""

    def __init__(self, mixer: Mixer):
        self.mixer = mixer
        self.dropouts = 0
        self.stream = None
        try:
            import sounddevice
        except (ImportError, OSError) as error:  # OSError: the PortAudio library is missing
            log.warning("no sound: %s", error)
            return
        try:
            self.stream = sounddevice.OutputStream(
                samplerate=RATE,
                channels=2,
                dtype="float32",
                blocksize=512,
                latency=0.04,
                callback=self._fill,
            )
            self.stream.start()
        except (sounddevice.PortAudioError, ValueError) as error:  # such as no speakers
            log.warning("no sound: %s", error)
            self.stream = None

    def _fill(self, out, frames, time, status) -> None:
        if status.output_underflow:
            self.dropouts += 1
        out[:] = self.mixer.render(frames)

    def close(self) -> None:
        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None
