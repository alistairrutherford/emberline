"""Fixed-step clock: the simulation always advances in equal steps."""

STEP_HZ = 60
STEP = 1.0 / STEP_HZ


class FixedClock:
    def __init__(self, step: float = STEP, max_frame: float = 0.25):
        self.step = step
        self.max_frame = max_frame  # a long stall slows the game instead of fast-forwarding it
        self.accumulator = 0.0

    def advance(self, elapsed: float) -> int:
        """Add real time and return how many simulation steps are now due."""
        self.accumulator += min(max(elapsed, 0.0), self.max_frame)
        steps = int(self.accumulator / self.step + 1e-9)
        self.accumulator = max(0.0, self.accumulator - steps * self.step)
        return steps

    @property
    def alpha(self) -> float:
        """How far the display is between the previous step (0) and the current one (1)."""
        return min(self.accumulator / self.step, 1.0)
