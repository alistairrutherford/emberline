"""Emberline, an arcade shooter about guarding living lanterns."""

import os
import sys


def choose_window_system(platform: str, env) -> None:
    """On a Wayland desktop, use X11 if it is there too, as it is on Ubuntu.

    GLFW's Wayland windows can lack a title bar, and on GNOME full screen can be drawn out of place.
    """
    if platform == "linux" and env.get("DISPLAY"):
        env.setdefault("PYGLFW_LIBRARY_VARIANT", "x11")


choose_window_system(sys.platform, os.environ)  # glfw reads this when it is first imported
