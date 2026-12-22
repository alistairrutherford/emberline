"""The ring-shaped sea. All distances along it must go through `delta`."""

WORLD_W = 15360.0  # eight 1920-unit screens
CEILING = 370.0  # leaves the top strip of the 1080-unit view free for the scanner


def wrap(x):
    """Position on the ring, in [0, WORLD_W). Works on floats and arrays."""
    return x % WORLD_W


def delta(start, end):
    """Shortest signed distance from start to end around the ring."""
    half = WORLD_W / 2
    return (end - start + half) % WORLD_W - half
