"""A simple computer player for the demo, balance checks and long-running tests."""

from .entities import Mood
from .game import Game
from .player import Controls
from .world import delta


def autopilot(game: Game) -> Controls:
    plan = _pursue(game)
    dodge = _dodge(game)
    p = game.player
    near = sum(abs(delta(p.x, t.x)) < 600 for t in (*game.siphons, *game.barbs, *game.foes))
    flare = near >= 9 and game.shield <= 0 and not game.held.flare
    x = float(p.facing) if game.undertow else plan.x  # outrun it
    return Controls(x, dodge or plan.y, plan.fire, flare, plan.slip)


def _dodge(game: Game) -> float:
    """Climb or dive away from the closest thing about to touch the courier."""
    p = game.player
    if game.shield > 0.5:
        return 0.0
    threats = [(b, b.vx, b.vy) for b in game.barbs] + [
        (t, t.vx, t.vy) for t in (*game.siphons, *game.foes)
    ]
    soonest, move = 0.45, 0.0  # seconds ahead to look
    for thing, vx, vy in threats:
        dx = delta(p.x, thing.x)
        closing = p.vx - vx
        when = dx / closing if abs(closing) > 1 else (0.0 if abs(dx) < 60 else 9.0)
        when = 0.0 if abs(dx) < 70 else when
        miss = thing.y + vy * when - p.y
        if 0 <= when < soonest and abs(miss) < 85:
            soonest = when
            move = -1.0 if miss > 0 else 1.0
            if p.y < game.terrain.height(p.x) + 110:
                move = 1.0  # no room below
    return move


def _pursue(game: Game) -> Controls:
    p = game.player

    def distance(thing) -> float:
        return abs(delta(p.x, thing.x))

    loose = [e for e in game.embers if not e.carried]
    dark = [lamp for lamp in game.lanterns if not lamp.lit]
    if game.carried and dark:
        return _fly_to(game, min(dark, key=distance))
    if loose:
        return _fly_to(game, min(loose, key=distance))
    if not game.siphons and not game.foes:
        return Controls(0.3 * p.facing)

    urgency = {Mood.FLEE: 0, Mood.DRAIN: 1500, Mood.ROAM: 4000}
    hunted = [(distance(s) + urgency[s.mood], i, s) for i, s in enumerate(game.siphons)]
    hunted += [(distance(f) + 1200, -1 - i, f) for i, f in enumerate(game.foes)]
    prey = min(hunted)[2]
    dx, dy = delta(p.x, prey.x), prey.y - p.y
    side = 1 if dx > 0 else -1
    if abs(dx) > 700:
        x = float(side)
    else:  # close in gently, turning if it is behind
        x = 0.25 * side if p.facing != side or abs(dx) > 350 else 0.0
    y = max(-1.0, min(1.0, dy / 60))
    return Controls(
        x, y, p.facing == side and abs(dx) < 1100 and abs(dy) < 45, slip=_should_slip(game, dx)
    )


def _should_slip(game: Game, dx: float) -> bool:
    right_way = dx * game.player.facing > 0
    return right_way and abs(dx) > 3600 and game.heat < 0.3 and not game.held.slip


def _fly_to(game: Game, goal) -> Controls:
    p = game.player
    dx = delta(p.x, goal.x)
    stopping = p.vx / p.tuning.drag  # how far it would coast from here
    push = (dx - stopping) / 150
    y = (goal.y - p.y) / 60 if abs(dx) < 900 else (0.0 - p.y) / 60
    return Controls(max(-1.0, min(1.0, push)), max(-1.0, min(1.0, y)))
