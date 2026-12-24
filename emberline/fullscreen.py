"""Switches the game's window between full screen and a normal window."""

import sys

import glfw

MAC_FULL_SCREEN = 1 << 14  # NSWindowStyleMaskFullScreen


class FullScreen:
    """Keeps the desktop's own resolution, so the picture stays sharp and nothing else moves."""

    def __init__(self, window):
        self.window = window
        self.place = (100, 100, 1280, 720)  # where to put the window back
        self.asked = False  # the last state asked for, as the player can also use the title bar
        self.mac_window = None
        if sys.platform == "darwin":
            # GLFW's own full screen can change a Mac's resolution, so use the system's instead.
            from rubicon.objc import ObjCInstance

            self.mac_window = ObjCInstance(glfw.get_cocoa_window(window))

    @property
    def on(self) -> bool:
        if self.mac_window:
            return bool(self.mac_window.styleMask & MAC_FULL_SCREEN)
        return bool(glfw.get_window_monitor(self.window))

    def set(self, on: bool) -> bool:
        """Returns whether anything changed."""
        if on == self.asked:
            return False
        self.asked = on
        if on == self.on:
            return False
        if self.mac_window:
            self.mac_window.toggleFullScreen(None)
        elif on:
            # Wayland never tells a program where its windows are.
            hidden = glfw.get_platform() == glfw.PLATFORM_WAYLAND
            position = (100, 100) if hidden else glfw.get_window_pos(self.window)
            place = (*position, *glfw.get_window_size(self.window))
            monitor = glfw.get_primary_monitor() if hidden else _monitor_showing(place)
            if not monitor:
                return False
            self.place = place
            mode = glfw.get_video_mode(monitor)
            glfw.set_window_monitor(self.window, monitor, 0, 0, *mode.size, mode.refresh_rate)
        else:
            glfw.set_window_monitor(self.window, None, *self.place, glfw.DONT_CARE)
        # Only the picture matters in full screen: the game does not use the mouse.
        cursor = glfw.CURSOR_HIDDEN if on else glfw.CURSOR_NORMAL
        glfw.set_input_mode(self.window, glfw.CURSOR, cursor)
        return True


def _monitor_showing(place):
    """The monitor with the most of the window on it."""
    areas = []
    for monitor in glfw.get_monitors():
        (x, y), size = glfw.get_monitor_pos(monitor), glfw.get_video_mode(monitor).size
        areas.append(overlap(place, (x, y, *size)))
    return glfw.get_monitors()[areas.index(max(areas))] if areas else None


def overlap(a, b) -> int:
    """Area shared by two rectangles, each given as x, y, width, height."""
    wide = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    high = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return max(wide, 0) * max(high, 0)
