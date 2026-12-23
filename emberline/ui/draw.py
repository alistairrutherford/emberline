"""Draws the menus with the game's own shapes and lettering."""

from ..input.devices import key_name
from ..render.palette import BARB, EMBER, LANTERN, NEEDLER, SIPHON, TEXT
from ..render.shapes import Shape, ShapeBatch
from ..render.text import draw_text
from ..settings import Settings
from .menu import TITLES, Menu

QUIET = (0.26, 0.34, 0.34, 0.9)
SHADE = {"title": 0.35, "over": 0.35}


def draw_menu(menu: Menu, batch: ShapeBatch, view_w: float) -> None:
    screen = menu.screen
    if not screen:
        return
    if batch.hud_start is None:
        batch.hud_start = batch.count
    shade = (0.0, 0.002, 0.006, SHADE.get(screen, 0.8))
    batch.add(Shape.PANEL, (0, 0), (view_w + 2, 542), shade)
    start = batch.count
    if screen == "title":
        draw_text(batch, "EMBERLINE", 0, 240, 22.0, LANTERN, 0.5)
        draw_text(batch, "KEEP THE LAST LIGHTS OF THE DEEP", 0, 180, 5.0, TEXT, 0.5)
    elif screen != "over":
        draw_text(batch, TITLES[screen], 0, 390, 12.0, LANTERN, 0.5)

    top = {"title": 60, "over": 60, "pause": 160, "settings": 290, "controls": 300}.get(
        screen, -430
    )
    if screen in ("help", "briefing"):
        _draw_help(batch, menu.settings)
    elif screen == "scores":
        _draw_scores(menu, batch)
    elif screen == "over" and menu.place:
        draw_text(batch, f"NUMBER {menu.place} OF YOUR BEST RUNS", 0, 130, 5.0, LANTERN, 0.5)
    elif screen == "over" and not menu.ranked:
        text = "ONLY RUNS FROM WAVE 1 COUNT AS BEST RUNS"
        draw_text(batch, text, 0, 130, 5.0, TEXT, 0.5)
    _draw_rows(menu, batch, top)
    if menu.notice:
        draw_text(batch, menu.notice, 0, -470, 4.5, EMBER, 0.5)
    batch.fit(start, view_w)


def _draw_rows(menu: Menu, batch: ShapeBatch, top: float) -> None:
    rows = menu.rows()
    gap = 64 if len(rows) < 10 else 60
    for i, row in enumerate(rows):
        y = top - i * gap
        chosen = i == menu.cursor
        color = LANTERN if chosen else TEXT
        if row.value or menu.screen in ("settings", "controls"):
            draw_text(batch, row.label, -30, y, 5.5, color, 1.0)
            value = f"- {row.value} +" if chosen and row.adjust else row.value
            draw_text(batch, value, 30, y, 5.5, color if chosen else QUIET)
        else:
            draw_text(batch, row.label, 0, y, 5.5, color, 0.5)
        if chosen:  # an ember beside the line, so the choice never depends on colour alone
            wide = 480 if menu.screen in ("settings", "controls") else 330
            batch.add(Shape.ORB, (-wide, y + 16), (7, 7), EMBER, glow=22.0)


def _draw_help(batch: ShapeBatch, settings: Settings) -> None:
    def key(action: str) -> str:
        return key_name(settings.keys[action][0])

    lines = [
        (Shape.LANTERN, LANTERN, (24, 34), "TEN LANTERNS LIGHT THE RING. KEEP THEM LIT."),
        (Shape.SIPHON, SIPHON, (26, 26), "SIPHONS DRAIN THEM. SHOOT THEM BEFORE THEY FINISH."),
        (Shape.SIPHON, EMBER, (26, 26), "A FULL SIPHON FLEES WITH THE EMBER. BRING IT DOWN."),
        (Shape.ORB, EMBER, (11, 11), "CATCH THE EMBER AND FLY IT TO ANY DARK LANTERN."),
        (
            Shape.PANEL,
            (0.03, 0.12, 0.14, 1.0),
            (30, 14),
            "THE SCANNER SHOWS ONLY WHERE LANTERNS BURN.",
        ),
        (Shape.NEEDLER, NEEDLER, (30, 17), "EVERYTHING ELSE THAT GLOWS WANTS TO SINK YOU."),
    ]
    for i, (shape, color, size, text) in enumerate(lines):
        y = 280 - i * 78
        batch.add(shape, (-640, y), size, color, glow=14.0)
        draw_text(batch, text, -560, y - 14, 4.4, TEXT)
    keys = [
        f"FLY {key('left')} - {key('right')} - {key('up')} - {key('down')}",
        f"FIRE {key('fire')}",
        f"FLARE {key('flare')} - CLEARS THE SCREEN",
        f"SLIPSTREAM {key('slip')} - DASHES AWAY",
    ]
    for i, text in enumerate(keys):
        draw_text(batch, text, 0, -205 - i * 50, 4.4, BARB, 0.5)


def _draw_scores(menu: Menu, batch: ShapeBatch) -> None:
    name = menu.settings.difficulty
    draw_text(batch, name.upper(), 0, 320, 5.5, EMBER, 0.5)
    table = menu.scores.tables[name]
    if not table:
        draw_text(batch, "NO RUNS YET", 0, 60, 6.0, QUIET, 0.5)
    for i, entry in enumerate(table):
        y = 230 - i * 70
        color = LANTERN if i == 0 else TEXT
        draw_text(batch, str(i + 1), -520, y, 5.5, color)
        draw_text(batch, str(entry.score), -190, y, 5.5, color, 1.0)
        draw_text(batch, f"WAVE {entry.wave}", -110, y, 5.5, color)
        draw_text(batch, entry.day, 170, y, 5.5, QUIET)
        if entry.speed < 100:
            draw_text(batch, f"{entry.speed}%", 540, y, 5.5, QUIET, 0.0)
