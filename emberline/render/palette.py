"""Colours, as linear RGB and opacity."""


def hot(color, amount: float):
    """The same colour made brighter than white can show, so that it blooms."""
    return (*(c * amount for c in color[:3]), color[3])


EMBER = (1.0, 0.36, 0.07, 1.0)
LANTERN = (1.0, 0.55, 0.16, 1.0)
COURIER = (0.95, 0.80, 0.62, 1.0)
SIPHON = (0.10, 0.75, 0.72, 1.0)
RIFT = (0.42, 0.12, 0.85, 1.0)
NEEDLER = (1.0, 0.16, 0.30, 1.0)
WEAVER = (0.95, 0.30, 0.80, 1.0)
BELLMAW = (0.85, 0.42, 0.30, 1.0)
SHOAL = (0.35, 0.55, 1.0, 1.0)
UNDERTOW = (0.20, 0.30, 0.95, 1.0)
BARB = (0.75, 1.0, 0.25, 1.0)
TEXT = (0.60, 0.72, 0.70, 0.9)
