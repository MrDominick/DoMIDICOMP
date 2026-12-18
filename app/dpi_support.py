"""Native-resolution Windows pixel UI and responsive window sizing.

The old DPI-unaware GDI mode let Windows enlarge every sprite and canvas at
125%. Request a per-monitor aware window instead; the Tk UI is deliberately
drawn at its existing 96-DPI design scale in physical pixels. System dialogs
and non-client window decorations can still follow Windows accessibility DPI.
"""
from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass


_DPI_SETUP_DONE = False
_DPI_SETUP_RESULT = "not-configured"
DESIGN_DPI = 96
DESIGN_TK_SCALING = DESIGN_DPI / 72.0

# Windows handles defined in windef.h; no startup manifest changes needed.
_DPI_CONTEXTS = ((-4, "per-monitor-v2"), (-3, "per-monitor"), (-2, "system-aware"))


def _win_function(dll, name, args, result):
    fn = getattr(dll, name, None)
    if fn is not None:
        fn.argtypes = args
        fn.restype = result
    return fn


def _request_windows_dpi(user32):
    """Run before the first Tk HWND; accept older Windows API fallbacks."""
    process = _win_function(user32, "SetProcessDpiAwarenessContext",
                            [ctypes.c_void_p], ctypes.c_int)
    if process is not None:
        for context, name in _DPI_CONTEXTS:
            if process(ctypes.c_void_p(context)):
                return name
            # A manifest or the bootloader may already have fixed the process.
            # A thread context can still select awareness for this UI thread.
            if ctypes.get_last_error() == 5:
                break

    thread = _win_function(user32, "SetThreadDpiAwarenessContext",
                           [ctypes.c_void_p], ctypes.c_void_p)
    if thread is not None:
        for context, name in _DPI_CONTEXTS:
            if thread(ctypes.c_void_p(context)):
                # Keep this context for the entire Tk UI thread.
                return name + "-thread"

    # Windows 8.1 fallback (modern Windows uses the contexts above).
    try:
        shcore = ctypes.WinDLL("shcore", use_last_error=True)
        setter = _win_function(shcore, "SetProcessDpiAwareness", [ctypes.c_int], ctypes.c_long)
        if setter is not None and setter(2) == 0:  # PROCESS_PER_MONITOR_DPI_AWARE
            return "per-monitor-legacy"
    except (AttributeError, OSError):
        pass
    legacy = _win_function(user32, "SetProcessDPIAware", [], ctypes.c_int)
    if legacy is not None and legacy():
        return "system-aware-legacy"
    return "windows-existing"


def configure_windows_dpi_compatibility() -> str:
    """Enable native pixels before Tk initializes; cache only the setup result."""
    global _DPI_SETUP_DONE, _DPI_SETUP_RESULT
    if _DPI_SETUP_DONE:
        return _DPI_SETUP_RESULT
    _DPI_SETUP_DONE = True
    if sys.platform != "win32":
        _DPI_SETUP_RESULT = "native"
        return _DPI_SETUP_RESULT
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        _DPI_SETUP_RESULT = _request_windows_dpi(user32)
    except (AttributeError, OSError, TypeError, ValueError):
        _DPI_SETUP_RESULT = "windows-existing"
    return _DPI_SETUP_RESULT


def configure_tk_pixel_scaling(root, dpi_mode):
    """Apply 100% design metrics to Tk point fonts before creating UI widgets.

    Negative font sizes, PhotoImage, canvas coordinates and fixed-pixel
    dimensions already use pixels. Only Tk's points-to-pixels conversion
    needs normalization. Native Linux/macOS behavior remains unchanged.
    """
    if dpi_mode != "native":
        root.tk.call("tk", "scaling", DESIGN_TK_SCALING)
    return float(root.tk.call("tk", "scaling"))


def window_dpi_info(root):
    """Record actual window awareness (not merely the requested mode).

    The Windows build's smoke test uses this to reject a virtualized EXE.
    """
    info = {"mode": root.dpi_mode,
            "screen_pixels": [root.winfo_screenwidth(), root.winfo_screenheight()],
            "tk_scaling": float(root.tk.call("tk", "scaling")),
            "window_awareness": None, "window_dpi": None}
    if sys.platform != "win32":
        return info
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        hwnd = ctypes.c_void_p(root.winfo_id())
        ctx = _win_function(user32, "GetWindowDpiAwarenessContext",
                            [ctypes.c_void_p], ctypes.c_void_p)
        awareness = _win_function(user32, "GetAwarenessFromDpiAwarenessContext",
                                  [ctypes.c_void_p], ctypes.c_int)
        dpi = _win_function(user32, "GetDpiForWindow", [ctypes.c_void_p], ctypes.c_uint)
        if ctx is not None and awareness is not None:
            value = awareness(ctx(hwnd))
            info["window_awareness"] = value if value >= 0 else None
        if dpi is not None:
            info["window_dpi"] = dpi(hwnd) or None
        if info["window_awareness"] is None:
            legacy = _win_function(user32, "IsProcessDPIAware", [], ctypes.c_int)
            if legacy is not None:
                info["window_awareness"] = 1 if legacy() else 0
    except (AttributeError, OSError, TypeError, ValueError):
        pass
    return info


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

    SystemParametersInfo is called in the DPI-aware UI thread, so
    Windows returns coordinates in the same pixel space that Tk uses. The taskbar is excluded from the work area.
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

    ``screen_width`` and ``screen_height`` are Tk's current pixel coordinates.
    With a DPI-aware window a 1920x1080 display stays 1920x1080 at 125%.
    When available,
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
        # visible even on smaller displays.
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
    # plus its heading and navigator. Cap the default at 330 physical pixels
    # so additional height on larger displays belongs to the note editor.
    default = min(330, max(190, round(h * 0.43)))
    mixer_min = min(140, max(105, round(default * 0.40)))
    editor_min = min(120, max(82, round(h * 0.11)))
    return default, mixer_min, editor_min
