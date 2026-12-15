"""Windows DPI compatibility and responsive window sizing for Tkinter.

Tkinter applications that are DPI-unaware are normally bitmap-scaled by Windows.
On Windows 10 1809+ and Windows 11, UNAWARE_GDISCALED keeps that compatible sizing
model while asking Windows to improve GDI text/primitive scaling.  This is a
pragmatic fit for this pixel-based Tk UI: every widget, canvas and custom-drawn
control is scaled consistently by Windows instead of mixing point fonts with
unscaled pixel geometry.

The window itself is sized against Tk's effective screen dimensions.  For a
DPI-unaware/GDI-scaled process those dimensions are DPI-virtualized, so a
1080p display at 125% is treated approximately as a 1536x864 logical workspace.
"""
from __future__ import annotations

import ctypes
import os
import sys
from dataclasses import dataclass

_DPI_SETUP_DONE = False
_DPI_SETUP_RESULT = "not-configured"


def configure_windows_dpi_compatibility() -> str:
    """Request GDI-scaled DPI-unaware mode before Tk creates its first HWND.

    Windows performs monitor scaling for the complete Tk window tree, avoiding
    the common mismatch where Tk point fonts grow but its pixel-based canvases,
    sliders and padding do not.  On older Windows builds, the process keeps its
    default DPI-unaware behavior (which is still system-scaled).
    """
    global _DPI_SETUP_DONE, _DPI_SETUP_RESULT
    if _DPI_SETUP_DONE:
        return _DPI_SETUP_RESULT
    _DPI_SETUP_DONE = True

    if os.name != "nt" and sys.platform != "win32":
        _DPI_SETUP_RESULT = "native"
        return _DPI_SETUP_RESULT

    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        setter = getattr(user32, "SetProcessDpiAwarenessContext", None)
        if setter is not None:
            setter.argtypes = [ctypes.c_void_p]
            setter.restype = ctypes.c_bool
            # DPI_AWARENESS_CONTEXT_UNAWARE_GDISCALED = (HANDLE)-5.
            if setter(ctypes.c_void_p(-5)):
                _DPI_SETUP_RESULT = "unaware-gdi-scaled"
                return _DPI_SETUP_RESULT

            # ERROR_ACCESS_DENIED means the process context was already fixed
            # (for example, by an executable manifest). Do not try to override it.
            error = ctypes.get_last_error()
            if error == 5:
                _DPI_SETUP_RESULT = "already-configured"
                return _DPI_SETUP_RESULT

        # On older Windows versions, keep the default DPI-unaware mode. Avoid
        # switching to system-aware mode: the UI uses pixel-based custom drawing
        # and is designed to be scaled consistently by the OS.
        _DPI_SETUP_RESULT = "windows-default"
    except (AttributeError, OSError, TypeError, ValueError):
        _DPI_SETUP_RESULT = "windows-default"
    return _DPI_SETUP_RESULT


@dataclass(frozen=True)
class WindowFit:
    screen_width: int
    screen_height: int
    width: int
    height: int
    min_width: int
    min_height: int
    x: int
    y: int
    compact: bool = False

    @property
    def geometry(self) -> str:
        return f"{self.width}x{self.height}+{self.x}+{self.y}"


def get_primary_work_area() -> tuple[int, int, int, int] | None:
    """Return the primary monitor work area as (x, y, width, height) on Windows.

    SystemParametersInfo is called after the DPI compatibility mode is set, so
    Windows returns coordinates in the same effective coordinate space that Tk
    uses for this process. The taskbar is excluded from the work area.
    """
    if sys.platform != "win32":
        return None

    class RECT(ctypes.Structure):
        _fields_ = [
            ("left", ctypes.c_long),
            ("top", ctypes.c_long),
            ("right", ctypes.c_long),
            ("bottom", ctypes.c_long),
        ]

    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        spi = user32.SystemParametersInfoW
        spi.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
        spi.restype = ctypes.c_bool
        rect = RECT()
        # SPI_GETWORKAREA = 0x0030
        if spi(0x0030, 0, ctypes.byref(rect), 0):
            width = int(rect.right - rect.left)
            height = int(rect.bottom - rect.top)
            if width > 0 and height > 0:
                return int(rect.left), int(rect.top), width, height
    except (AttributeError, OSError, TypeError, ValueError):
        pass
    return None


def calculate_window_fit(
    screen_width: int,
    screen_height: int,
    preferred_width: int = 1350,
    preferred_height: int = 860,
    work_area: tuple[int, int, int, int] | None = None,
) -> WindowFit:
    """Fit the app to the effective desktop, leaving room for OS chrome.

    ``screen_width`` and ``screen_height`` are Tk's coordinates. In the
    Windows GDI-scaled compatibility mode they are DPI-virtualized (for example
    a 1920x1080 display at 125% is approximately 1536x864). When available,
    ``work_area`` excludes the Windows taskbar. The window's own title bar and a
    small safety margin are reserved before selecting its client height.
    """
    sw = max(480, int(screen_width))
    sh = max(340, int(screen_height))

    if work_area is not None:
        left, top, work_width, work_height = map(int, work_area)
        work_width = max(480, work_width)
        work_height = max(340, work_height)
        # Reserve title-bar/border height while keeping the full editor dock
        # visible on the common 1080p / 125% desktop profile.
        horizontal_reserve = max(24, round(work_width * 0.02))
        vertical_reserve = max(52, round(work_height * 0.07))
        available_width = work_width - horizontal_reserve * 2
        available_height = work_height - vertical_reserve
        origin_x, origin_y = left, top
    else:
        # Non-Windows fallback (and Windows if SPI_GETWORKAREA is unavailable).
        left = top = 0
        horizontal_reserve = max(24, round(sw * 0.04))
        vertical_reserve = max(64, round(sh * 0.12))
        available_width = sw - horizontal_reserve * 2
        available_height = sh - vertical_reserve
        work_width, work_height = sw, sh
        origin_x, origin_y = 0, 0

    width = min(int(preferred_width), max(480, available_width), max(480, work_width - 20))
    height = min(int(preferred_height), max(340, available_height), max(340, work_height - 44))
    width = max(480, width)
    height = max(340, height)

    min_width = min(910, max(480, width - 96))
    min_height = min(680, max(340, height - 96))
    # ``geometry()`` describes the Tk client area, while the native title bar
    # and window frame add a little outer height/width.  Center using the outer
    # estimate so the bottom border does not fall below the taskbar work area.
    outer_width = width + 16
    outer_height = height + 30
    x = max(origin_x, origin_x + (work_width - outer_width) // 2)
    y = max(origin_y, origin_y + (work_height - outer_height) // 2)
    compact = work_height <= 920 or width < 1280

    return WindowFit(
        screen_width=sw,
        screen_height=sh,
        width=width,
        height=height,
        min_width=min_width,
        min_height=min_height,
        x=x,
        y=y,
        compact=compact,
    )


def mixer_heights(window_height: int) -> tuple[int, int, int]:
    """Return (default dock height, dock minimum, editor minimum)."""
    h = max(340, int(window_height))
    # The dock needs enough room for its fixed-height channel strips (258 px)
    # plus its heading, horizontal navigator and outer padding.  A 44% share
    # keeps the full Mixer visible on the common 1080p/125% effective desktop.
    default = min(330, max(190, round(h * 0.43)))
    mixer_min = min(140, max(105, round(default * 0.40)))
    editor_min = min(120, max(82, round(h * 0.11)))
    return default, mixer_min, editor_min
