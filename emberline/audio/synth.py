"""Every sound in the game, made from arithmetic at start-up. There are no recordings.

The palette is bells, water and breath: warm for lanterns and embers, hollow for the deep.
"""

import numpy as np

RATE = 48000
LOOP_SECONDS = 4
LOOP = RATE * LOOP_SECONDS

# One note per lantern, in hertz. Spread wide, so the chord thins out clearly as they go dark.
CHORD = (73.42, 110.0, 146.83, 185.0, 220.0, 246.94, 329.63, 369.99, 493.88, 554.37)


def _time(seconds: float) -> np.ndarray:
    return np.arange(int(seconds * RATE)) / RATE


def _tone(frequency, t: np.ndarray, phase=0.0) -> np.ndarray:
    """A sine whose frequency may change over time."""
    cycles = np.cumsum(np.broadcast_to(frequency, t.shape)) / RATE
    return np.sin(2 * np.pi * cycles + phase)


def _noise(rng, n: int, low: float, high: float) -> np.ndarray:
    """Noise limited to a band. It repeats seamlessly, so it can also be looped."""
    f = np.fft.rfftfreq(n, 1 / RATE)
    shape = 1 / (1 + (low / np.maximum(f, 1)) ** 4) / (1 + (f / high) ** 4)
    spectrum = shape * np.exp(2j * np.pi * rng.uniform(0, 1, len(f)))
    spectrum[0] = 0
    out = np.fft.irfft(spectrum, n)
    return out / np.abs(out).max()


def _bell(frequency: float, t: np.ndarray, decay: float) -> np.ndarray:
    """A struck, slightly inharmonic tone."""
    partials = ((1.0, 1.0, 1.0), (2.01, 0.5, 1.7), (3.02, 0.22, 2.6), (4.97, 0.10, 4.2))
    return sum(a * np.sin(2 * np.pi * frequency * r * t) * np.exp(-t * decay * d)
               for r, a, d in partials)  # fmt: skip


def _sequence(notes, gap: float, decay: float, seconds: float) -> np.ndarray:
    t = _time(seconds)
    out = np.zeros(len(t))
    for i, note in enumerate(notes):
        start = int(i * gap * RATE)
        out[start:] += _bell(note, t[: len(t) - start], decay)
    return out


def _finish(sound: np.ndarray, peak: float) -> np.ndarray:
    """Set the loudness, and soften both ends so nothing clicks."""
    sound = sound / np.abs(sound).max() * peak
    attack, release = min(48, len(sound)), min(480, len(sound))
    sound[:attack] *= np.linspace(0, 1, attack)
    sound[-release:] *= np.linspace(1, 0, release)
    return sound.astype(np.float32)


def make_sounds() -> dict[str, np.ndarray]:
    rng = np.random.default_rng(5)
    sounds = {}

    for i, pitch in enumerate((1.0, 1.06, 0.95)):
        t = _time(0.16)
        body = _tone((420 + 900 * np.exp(-t * 45)) * pitch, t) * np.exp(-t * 26)
        air = _noise(rng, len(t), 1500, 5000) * np.exp(-t * 60)
        sounds[f"fire{i}"] = _finish(body + 0.5 * air, 0.16)

    t = _time(0.5)
    bubble = _tone(180 + 520 * t / 0.5 + 60 * np.sin(t * 90), t) * np.exp(-t * 9)
    sounds["kill"] = _finish(bubble + _noise(rng, len(t), 200, 1800) * np.exp(-t * 14), 0.34)
    crunch = _noise(rng, len(t), 300, 3500) * np.exp(-t * 16)
    sounds["foe_down"] = _finish(crunch + _tone(300 * np.exp(-t * 5), t) * np.exp(-t * 8), 0.36)

    sounds["stolen"] = _finish(_sequence((392.0, 311.1, 233.1), 0.15, 4.5, 1.1), 0.34)
    sounds["caught"] = _finish(_sequence((440.0, 659.3), 0.07, 7, 0.6), 0.32)
    sounds["relit"] = _finish(_sequence((293.7, 440.0, 587.3, 740.0, 1108.7), 0.08, 2.6, 2.0), 0.42)
    sounds["wave_held"] = _finish(
        _sequence((293.7, 370.0, 493.9, 554.4, 740.0), 0.17, 1.8, 3.0), 0.4
    )
    sounds["extra_life"] = _finish(_sequence((587.3, 740.0, 880.0, 1174.7), 0.06, 4, 1.2), 0.36)
    sounds["respawn"] = _finish(_sequence((220.0, 329.6, 440.0), 0.05, 4, 0.9), 0.28)

    t = _time(1.6)
    fall = _tone(150 * np.exp(-t * 1.6) + 32, t) * np.exp(-t * 2)
    sounds["lost"] = _finish(fall + 0.4 * _noise(rng, len(t), 60, 500) * np.exp(-t * 3), 0.42)
    boom = _tone(95 * np.exp(-t * 3) + 30, t) * np.exp(-t * 2.6)
    sounds["hit"] = _finish(boom + 0.9 * _noise(rng, len(t), 80, 1600) * np.exp(-t * 5), 0.55)

    t = _time(3.0)
    swell = np.sin(np.pi * np.minimum(t / 3.0, 1)) ** 1.5
    depths = _tone(55 - 6 * t, t) + 0.7 * _tone(58.3 - 6 * t, t) + 0.4 * _tone(110 - 20 * t, t)
    sounds["blackout"] = _finish(depths * swell, 0.5)

    t = _time(0.22)
    sounds["spit"] = _finish(_tone(760 * np.exp(-t * 9), t) * np.exp(-t * 18), 0.18)
    gulp = _tone(130 + 240 * (t / 0.22) ** 2, t) * np.sin(np.pi * t / 0.22)
    sounds["swallow"] = _finish(gulp, 0.24)
    t = _time(0.4)
    twang = sum(np.sin(2 * np.pi * 690 * k * t) * np.exp(-t * 9 * k) / k for k in range(1, 7))
    sounds["cut"] = _finish(twang, 0.24)

    t = _time(1.4)
    rise = np.minimum(t / 0.9, 1) ** 2 * np.exp(-np.maximum(t - 0.9, 0) * 7)
    growl = _tone(46 + 30 * t, t) + 0.8 * _noise(rng, len(t), 50, 320)
    sounds["undertow"] = _finish(growl * rise, 0.45)

    t = _time(2.0)
    wash = _noise(rng, len(t), 900, 7000) * np.exp(-t * 3)
    glow = sum(_bell(f, t, 2.2) for f in (587.3, 880.0, 1480.0))
    sounds["flare"] = _finish(wash * 1.2 + glow * 0.6, 0.45)
    t = _time(0.7)
    arc = np.sin(np.pi * t / 0.7) ** 2
    sounds["slip"] = _finish((_noise(rng, len(t), 400, 3200) + _tone(200 + 700 * t, t)) * arc, 0.36)
    t = _time(1.1)
    sputter = (np.sin(2 * np.pi * (15 * t - 5 * t**2)) > 0) * np.exp(-t * 2.4)
    sounds["overheat"] = _finish(_noise(rng, len(t), 120, 1400) * sputter, 0.36)
    return sounds


# Continuous layers after the ten chord notes, in the order make_loops() stacks them.
LAYERS = ("engine", "water", "undertow", "dark")


def make_loops() -> np.ndarray:
    """One row per chord note and layer, each LOOP samples long and seamless."""
    rng = np.random.default_rng(9)
    t = np.arange(LOOP) / RATE
    rows = []
    for note in CHORD:
        # Whole numbers of cycles per loop, so the end meets the beginning.
        base = round(note * LOOP_SECONDS) / LOOP_SECONDS
        beat = 1 / LOOP_SECONDS
        voice = np.sin(2 * np.pi * base * t) + 0.6 * np.sin(2 * np.pi * (base + beat) * t)
        voice += 0.25 * np.sin(2 * np.pi * base * 2 * t) + 0.08 * np.sin(2 * np.pi * base * 3 * t)
        rows.append(voice / 1.9)
    hum = 0.5 * np.sin(2 * np.pi * 62 * t) + 0.3 * np.sin(2 * np.pi * 93.25 * t)
    rows.append(0.6 * _noise(rng, LOOP, 90, 520) + hum)
    rows.append(_noise(rng, LOOP, 60, 380) * (0.75 + 0.25 * np.sin(2 * np.pi * t / LOOP_SECONDS)))
    rows.append(_noise(rng, LOOP, 35, 160) * (0.6 + 0.4 * np.sin(2 * np.pi * 1.25 * t)))
    rows.append(np.sin(2 * np.pi * 49 * t) + 0.8 * np.sin(2 * np.pi * 52 * t))
    return np.array(rows, np.float32)
