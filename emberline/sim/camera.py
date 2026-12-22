"""Camera that looks ahead of the courier."""

from math import exp

from .clock import STEP

LEAD = 320.0  # puts the courier on the trailing third of a 1920-unit view
RATE = 5.5  # per second


class Camera:
    """Stores only an offset from the courier, so the seam never affects it."""

    def __init__(self, facing: int = 1):
        self.offset = facing * LEAD
        self.velocity = 0.0

    def step(self, facing: int) -> None:
        # Critically damped spring: eases across on reversal without overshooting.
        target = facing * LEAD
        gap = self.offset - target
        push = (self.velocity + RATE * gap) * STEP
        decay = exp(-RATE * STEP)
        self.velocity = (self.velocity - RATE * push) * decay
        self.offset = target + (gap + push) * decay
