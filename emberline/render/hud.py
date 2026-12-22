"""Score, lives and messages."""

from math import pi

from ..sim import rules
from ..sim.entities import Mood
from ..sim.game import Game
from .palette import COURIER, EMBER, LANTERN, NEEDLER, RIFT, TEXT
from .shapes import Shape, ShapeBatch
from .text import draw_text

MESSAGE_TIME = 2.6


def draw_hud(game: Game, batch: ShapeBatch, view_w: float, hints: bool = False) -> None:
    edge = view_w - 28
    draw_text(batch, f"{game.score:06d}", -edge, 484, 5.0, TEXT)
    for i in range(min(game.lives, 8)):
        batch.add(Shape.COURIER, (10 - edge + i * 34, 452), (13, 9), COURIER, pi / 2, 5.0)
    for i in range(min(game.flares, 8)):
        batch.add(Shape.ORB, (8 - edge + i * 24, 424), (5, 5), LANTERN, glow=9.0)
    _draw_heat(game, batch, -edge)
    draw_text(batch, f"WAVE {game.wave}", edge, 484, 5.0, TEXT, 1.0)
    remaining = game.left + len(game.siphons) + len(game.queue) + game.groups
    draw_text(batch, f"{remaining} LEFT", edge, 446, 3.2, TEXT, 1.0)
    centred = batch.count
    _draw_message(game, batch)
    if hints and (hint := current_hint(game)):
        draw_text(batch, hint, 0, -505, 4.6, TEXT, 0.5)
    batch.fit(centred, view_w)


def current_hint(game: Game) -> str:
    """What a newcomer should do next, during the first two waves."""
    if game.wave > 2 or not game.flying or game.rest > 0:
        return ""
    if game.carried:
        return "FLY THE EMBER TO A RINGED LANTERN"
    if game.embers:
        return "CATCH THE FALLING EMBER"
    if any(s.mood is Mood.FLEE for s in game.siphons):
        return "AN EMBER IS STOLEN - CHASE THE BRIGHT DOT ON THE SCANNER"
    if any(lamp.drained for lamp in game.lanterns):
        return "A LANTERN IS DRAINING WHERE THE SCANNER GLOWS ORANGE"
    return ""


def _draw_heat(game: Game, batch: ShapeBatch, left: float) -> None:
    """Slipstream heat: past the mark, another dash would stall the engine."""
    length = 150.0
    batch.add(Shape.BEAM, (left + length / 2, 400), (length / 2, 3), (0.02, 0.05, 0.06, 1))
    heat = min(game.heat / 1.2, 1.0)
    risky = game.heat + rules.SLIP_HEAT > 1
    if heat > 0.02:
        color = NEEDLER if game.stalled > 0 else EMBER if risky else LANTERN
        half = max(length * heat / 2, 3)
        batch.add(Shape.BEAM, (left + half, 400), (half, 3), color, glow=6.0)
    if game.stalled > 0:
        draw_text(batch, "ENGINE OUT", left, 376, 2.8, NEEDLER)


HINTS = {
    1: "KEEP THE LANTERNS LIT",
    2: "THEY SPIT BARBS NOW",
    3: "A NEEDLER LEADS YOU - CHANGE SPEED",
    4: "A SHOAL SCATTERS - THEN TURN ON IT",
    5: "WEAVERS STRING THREADS - CUT THEM",
    6: "A BELLMAW SWALLOWS SHOTS - WAIT",
}


def _draw_message(game: Game, batch: ShapeBatch) -> None:
    def show(title: str, detail: str, color) -> None:
        draw_text(batch, title, 0, 262, 13.0, color, 0.5)
        draw_text(batch, detail, 0, 208, 5.0, TEXT, 0.5)

    if game.over:
        show("THE LAST COURIER", f"SCORE {game.score} - WAVE {game.wave}", EMBER)
    elif game.rest > 0:
        returned = f" - {game.returned} RELIT" if game.returned else ""
        show(f"WAVE {game.wave} HELD", f"LANTERN BONUS {game.bonus}{returned}", LANTERN)
    elif 0 < game.dark_time < MESSAGE_TIME:
        show("BLACKOUT", "HUNT DOWN AN EMBER", RIFT)
    elif game.wave_time < MESSAGE_TIME:
        show(f"WAVE {game.wave}", HINTS.get(game.wave, "THEY COME TOGETHER NOW"), LANTERN)
    elif game.undertow and not game.undertow.leaving:
        draw_text(batch, "UNDERTOW - FLY", 0, 208, 5.0, RIFT, 0.5)
