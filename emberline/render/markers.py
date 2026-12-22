"""Optional rings that mark threats and embers by shape, for anyone who finds colour unreliable."""

from ..sim.entities import Mood
from ..sim.game import Game
from .shapes import Shape, ShapeBatch

WHITE = (0.9, 0.9, 0.9)


def draw_markers(game: Game, batch: ShapeBatch, view, place) -> None:
    def ring(thing, *sizes: float) -> None:
        at = place(thing)
        color = (*WHITE, 0.85 * max(view.brightness(*at), 0.1))
        for size in sizes:
            batch.add(Shape.RING, at, (size, size), color)

    # One ring is a danger; two rings hold an ember you can win back.
    for siphon in game.siphons:
        ring(siphon, *((56, 64) if siphon.mood is Mood.FLEE else (56,)))
    for foe in game.foes:
        ring(foe, foe.radius + 14 if not foe.school else 20)
    for barb in game.barbs:
        ring(barb, 22)
    for ember in game.embers:
        ring(ember, 22, 30)
