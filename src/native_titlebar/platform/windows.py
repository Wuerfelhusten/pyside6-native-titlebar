# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Modding Forge

"""Copyright (c) Modding Forge.

Win32 owns the frame; Qt owns and paints the client and caption buttons.

WM_NCCALCSIZE moves the caption into the client area while the native resize
borders, shadow, snapping, and system menu remain. WM_NCHITTEST reports the
caption, caption buttons, and top resize border. No extra runtime is required.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import functools
import logging
import sys
from typing import TYPE_CHECKING
import weakref

from native_titlebar import errors
from native_titlebar import geometry

if TYPE_CHECKING:
    from collections.abc import Callable
    from collections.abc import Sequence

_logger = logging.getLogger(__name__)
_MINIMUM_WINDOWS_BUILD = 17763
_WINDOWS_11_BUILD = 22000
_DWMWA_VISIBLE_FRAME_BORDER_THICKNESS = 37
_CAPTION_HEIGHT = 32
_TALL_CAPTION_HEIGHT = 48
_BUTTON_WIDTH = 46

_WM_NCCALCSIZE = 0x0083
_WM_NCHITTEST = 0x0084
_WM_NCACTIVATE = 0x0086
_WM_NCMOUSEMOVE = 0x00A0
_WM_NCLBUTTONDOWN = 0x00A1
_WM_NCLBUTTONUP = 0x00A2
_WM_NCLBUTTONDBLCLK = 0x00A3
_WM_SYSCOMMAND = 0x0112
_WM_NCMOUSELEAVE = 0x02A2
_WM_GETTITLEBARINFOEX = 0x033F
# TITLEBARINFOEX.rgrect indices of the caption buttons.
_TITLEBAR_INDEX = {
    geometry.HitArea.MINIMIZE: 2,
    geometry.HitArea.MAXIMIZE: 3,
    geometry.HitArea.CLOSE: 5,
}

_GWL_STYLE = -16
_WS_CAPTION = 0x00C00000
_WS_MINIMIZEBOX = 0x00020000
_WS_MAXIMIZEBOX = 0x00010000
_SM_CYSIZEFRAME = 33
_SM_CXPADDEDBORDER = 92
_SC_MINIMIZE = 0xF020
_SC_MAXIMIZE = 0xF030
_SC_RESTORE = 0xF120
_SC_CLOSE = 0xF060
# SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED
_SWP_FRAME_CHANGED = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020
_TME_LEAVE = 0x0002
_TME_NONCLIENT = 0x0010

_BUTTON_AREAS = frozenset(
    {
        geometry.HitArea.MINIMIZE,
        geometry.HitArea.MAXIMIZE,
        geometry.HitArea.CLOSE,
    }
)


class _Margins(ctypes.Structure):  # pylint: disable=too-few-public-methods
    """Win32 MARGINS for DwmExtendFrameIntoClientArea."""

    _fields_ = (
        ("left", ctypes.c_int),
        ("right", ctypes.c_int),
        ("top", ctypes.c_int),
        ("bottom", ctypes.c_int),
    )


class _NcCalcSizeParams(  # pylint: disable=too-few-public-methods
    ctypes.Structure
):
    """Win32 NCCALCSIZE_PARAMS; rgrc[0] receives the new client rectangle."""

    _fields_ = (("rgrc", wintypes.RECT * 3), ("lppos", ctypes.c_void_p))


class _TitleBarInfoEx(  # pylint: disable=too-few-public-methods
    ctypes.Structure
):
    """Win32 TITLEBARINFOEX; Windows reads caption button rectangles here."""

    _fields_ = (
        ("cbSize", wintypes.DWORD),
        ("rcTitleBar", wintypes.RECT),
        ("rgstate", wintypes.DWORD * 6),
        ("rgrect", wintypes.RECT * 6),
    )


class _TrackMouseEvent(  # pylint: disable=too-few-public-methods
    ctypes.Structure
):
    """Win32 TRACKMOUSEEVENT for non-client leave notifications."""

    _fields_ = (
        ("cbSize", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("hwndTrack", wintypes.HWND),
        ("dwHoverTime", wintypes.DWORD),
    )


@functools.cache
def _user32() -> ctypes.WinDLL:
    """Loads user32 once with explicit signatures for every used function."""
    api = ctypes.WinDLL("user32", use_last_error=True)
    for name in ("DefWindowProcW", "PostMessageW"):
        getattr(api, name).argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
    api.DefWindowProcW.restype = ctypes.c_ssize_t
    api.PostMessageW.restype = wintypes.BOOL
    api.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    api.GetWindowLongW.restype = wintypes.LONG
    api.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    api.GetClientRect.restype = wintypes.BOOL
    api.ScreenToClient.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.POINT),
    ]
    api.ScreenToClient.restype = wintypes.BOOL
    api.ClientToScreen.argtypes = api.ScreenToClient.argtypes
    api.ClientToScreen.restype = wintypes.BOOL
    api.IsZoomed.argtypes = [wintypes.HWND]
    api.IsZoomed.restype = wintypes.BOOL
    api.GetDpiForWindow.argtypes = [wintypes.HWND]
    api.GetDpiForWindow.restype = wintypes.UINT
    api.GetSystemMetricsForDpi.argtypes = [ctypes.c_int, wintypes.UINT]
    api.GetSystemMetricsForDpi.restype = ctypes.c_int
    api.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    api.SetWindowPos.restype = wintypes.BOOL
    api.TrackMouseEvent.argtypes = [ctypes.POINTER(_TrackMouseEvent)]
    api.TrackMouseEvent.restype = wintypes.BOOL
    return api


@functools.cache
def _dwmapi() -> ctypes.WinDLL:
    """Loads dwmapi once with explicit signatures."""
    api = ctypes.WinDLL("dwmapi")
    api.DwmExtendFrameIntoClientArea.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(_Margins),
    ]
    api.DwmExtendFrameIntoClientArea.restype = ctypes.c_long
    api.DwmGetWindowAttribute.argtypes = [
        wintypes.HWND,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    api.DwmGetWindowAttribute.restype = ctypes.c_long
    return api


def requireSupportedWindows() -> None:
    """Rejects platforms without the required Win32 DPI and frame APIs.

    Raises:
        UnsupportedPlatformError: If Windows is absent or older than 1809.
    """
    if sys.platform != "win32":
        msg = "NativeWindow requires Windows 10 1809+ or Windows 11."
        raise errors.UnsupportedPlatformError(msg)
    if sys.getwindowsversion().build < _MINIMUM_WINDOWS_BUILD:
        msg = "Windows 10 version 1809 (build 17763) or newer is required."
        raise errors.UnsupportedPlatformError(msg)


class Win32Frame:
    """Moves the caption of an existing Qt HWND into its client area.

    All calls run on the owning window's GUI thread. Window messages arrive
    through handleMessage() from the Qt window's nativeEvent().

    Attributes:
        hwnd: Existing native window handle owned by Qt.
        attached: Whether this frame still customizes the HWND.
    """

    def __init__(self, hwnd: int, changed: Callable[[], None]) -> None:
        """Prepares the frame and registers a weak change callback.

        Call apply() once handleMessage() receives this window's messages.

        Args:
            hwnd: Existing Qt window handle.
            changed: Bound method notified when caption state changes.

        Raises:
            UnsupportedPlatformError: If the platform is not supported.
        """
        requireSupportedWindows()
        self.hwnd = hwnd
        self.attached = True
        # A Win32 frame must not keep a deleted QWidget alive.
        self._changed = weakref.WeakMethod(changed)
        self._tall = False
        self._regions: tuple[geometry.Rect, ...] = ()
        self._hovered: geometry.HitArea | None = None
        self._pressed: geometry.HitArea | None = None
        self._tracking = False

    def apply(self) -> None:
        """Extends the client area over the caption.

        Raises:
            OSError: If Windows rejects the frame change.
        """
        # One DWM pixel keeps the native shadow and the Windows 10 top edge.
        self._extend_frame(_Margins(0, 0, 1, 0))
        # WM_NCCALCSIZE arrives synchronously and must reach handleMessage().
        self._frame_changed()
        _logger.info("Customized Win32 frame of Qt HWND=%s", self.hwnd)

    def _extend_frame(self, margins: _Margins) -> None:
        """Applies DWM frame margins, raising OSError on failure."""
        result = int(
            _dwmapi().DwmExtendFrameIntoClientArea(
                self.hwnd, ctypes.byref(margins)
            )
        )
        if result < 0:
            raise ctypes.WinError(result)

    def _frame_changed(self) -> None:
        """Makes Windows recalculate the non-client area immediately."""
        if not _user32().SetWindowPos(
            self.hwnd, None, 0, 0, 0, 0, _SWP_FRAME_CHANGED
        ):
            raise ctypes.WinError(ctypes.get_last_error())

    def _style(self) -> int:
        """Returns the window style bits."""
        return int(_user32().GetWindowLongW(self.hwnd, _GWL_STYLE)) & (
            0xFFFFFFFF
        )

    def _scale(self) -> float:
        """Returns the window DPI relative to 96."""
        return int(_user32().GetDpiForWindow(self.hwnd)) / 96

    def _maximized(self) -> bool:
        """Returns whether Windows reports the window as maximized."""
        return bool(_user32().IsZoomed(self.hwnd))

    def _frame_thickness(self) -> int:
        """Returns the DPI-aware resize border thickness in physical pixels."""
        api = _user32()
        dpi = int(api.GetDpiForWindow(self.hwnd))
        return int(api.GetSystemMetricsForDpi(_SM_CYSIZEFRAME, dpi)) + int(
            api.GetSystemMetricsForDpi(_SM_CXPADDEDBORDER, dpi)
        )

    def _buttons(self) -> tuple[geometry.HitArea, ...]:
        """Returns the caption buttons enabled by the window style."""
        style = self._style()
        if not style & _WS_CAPTION:
            return ()
        buttons = []
        if style & _WS_MINIMIZEBOX:
            buttons.append(geometry.HitArea.MINIMIZE)
        if style & _WS_MAXIMIZEBOX:
            buttons.append(geometry.HitArea.MAXIMIZE)
        buttons.append(geometry.HitArea.CLOSE)
        return tuple(buttons)

    def metrics(self) -> tuple[int, int, int, int]:
        """Returns physical caption height, left/right insets, and width.

        Raises:
            OSError: If the client rectangle cannot be read.
        """
        client = wintypes.RECT()
        if not _user32().GetClientRect(self.hwnd, ctypes.byref(client)):
            raise ctypes.WinError(ctypes.get_last_error())
        buttons = self._buttons()
        if not buttons:
            return 0, 0, 0, client.right
        scale = self._scale()
        logical = _TALL_CAPTION_HEIGHT if self._tall else _CAPTION_HEIGHT
        button = round(_BUTTON_WIDTH * scale)
        return round(logical * scale), 0, button * len(buttons), client.right

    def captionState(self) -> geometry.CaptionState:
        """Returns the caption buttons and their pointer states."""
        return geometry.CaptionState(
            buttons=self._buttons(),
            hovered=self._hovered,
            pressed=self._pressed,
            maximized=self._maximized(),
        )

    def regions(self) -> tuple[tuple[int, int, int, int], ...]:
        """Returns the last committed physical drag rectangles."""
        return tuple((r.x, r.y, r.width, r.height) for r in self._regions)

    def setRegions(self, rectangles: Sequence[geometry.Rect]) -> None:
        """Stores drag rectangles used by WM_NCHITTEST.

        Args:
            rectangles: Draggable rectangles in client-relative physical pixels.
        """
        self._regions = tuple(rectangles)
        _logger.debug("HWND=%s drag rectangles=%s", self.hwnd, self.regions())

    def setTall(self, *, tall: bool) -> None:
        """Selects the standard or tall caption height.

        Args:
            tall: Whether to use the taller caption area.
        """
        self._tall = tall

    def layout(self) -> geometry.CaptionLayout:
        """Returns the physical caption geometry for hit testing."""
        height, _, right, width = self.metrics()
        buttons = self._buttons()
        size = right // len(buttons) if buttons else 0
        left = width - right
        return geometry.CaptionLayout(
            width=width,
            height=height,
            resize_border=0 if self._maximized() else self._frame_thickness(),
            buttons=tuple(
                (area, geometry.Rect(left + index * size, 0, size, height))
                for index, area in enumerate(buttons)
            ),
            drag=self._regions,
        )

    def handleMessage(
        self, message: int, wparam: int, lparam: int
    ) -> int | None:
        """Answers caption-related window messages.

        Args:
            message: Window message identifier.
            wparam: Message WPARAM.
            lparam: Message LPARAM.

        Returns:
            The message result, or None to continue with Qt's default handling.
        """
        if not self.attached:
            return None
        if message == _WM_NCCALCSIZE:
            return self._calc_size(message, wparam, lparam)
        if message == _WM_NCHITTEST:
            return self._hit_test(lparam)
        if message == _WM_NCACTIVATE:
            # -1 keeps activation semantics without repainting a legacy frame.
            return int(_user32().DefWindowProcW(self.hwnd, message, wparam, -1))
        if message == _WM_GETTITLEBARINFOEX:
            return self._title_bar_info(message, wparam, lparam)
        return self._button_message(message, wparam, lparam)

    def _title_bar_info(self, message: int, wparam: int, lparam: int) -> int:
        """Reports the real caption buttons, which Snap Layouts relies on.

        DefWindowProc derives these rectangles from the removed native
        caption, which leaves a one-pixel maximize button in normal windows.
        """
        result = int(
            _user32().DefWindowProcW(self.hwnd, message, wparam, lparam)
        )
        layout = self.layout()
        origin = wintypes.POINT(0, 0)
        if not lparam or not _user32().ClientToScreen(
            self.hwnd, ctypes.byref(origin)
        ):
            return result
        info = _TitleBarInfoEx.from_address(lparam)

        def screen(rect: geometry.Rect) -> wintypes.RECT:
            """Converts a client rectangle to screen coordinates."""
            return wintypes.RECT(
                origin.x + rect.x,
                origin.y + rect.y,
                origin.x + rect.right(),
                origin.y + rect.bottom(),
            )

        info.rcTitleBar = screen(
            geometry.Rect(0, 0, layout.width, layout.height)
        )
        for area, rect in layout.buttons:
            info.rgrect[_TITLEBAR_INDEX[area]] = screen(rect)
        return result

    def _calc_size(self, message: int, wparam: int, lparam: int) -> int | None:
        """Keeps native side and bottom borders while removing the caption."""
        if not wparam or not self._style() & _WS_CAPTION:
            return None
        params = _NcCalcSizeParams.from_address(lparam)
        top = params.rgrc[0].top
        _user32().DefWindowProcW(self.hwnd, message, wparam, lparam)
        params.rgrc[0].top = top
        if self._maximized():
            # Maximized windows extend past the monitor by their frame.
            params.rgrc[0].top += self._frame_thickness()
        else:
            # Windows 11 paints a visible top border over the client area.
            # Leaving it non-client also lets Snap Layouts open for normal
            # windows; without it, Windows never starts its hover tracking.
            border = self._visible_border()
            params.rgrc[0].top += border
            params.rgrc[0].bottom += border
        return 0

    def _visible_border(self) -> int:
        """Returns the Windows 11 visible frame border, or zero before it."""
        if sys.getwindowsversion().build < _WINDOWS_11_BUILD:
            return 0
        thickness = wintypes.UINT()
        result = int(
            _dwmapi().DwmGetWindowAttribute(
                self.hwnd,
                _DWMWA_VISIBLE_FRAME_BORDER_THICKNESS,
                ctypes.byref(thickness),
                ctypes.sizeof(thickness),
            )
        )
        return int(thickness.value) if result >= 0 else 1

    def _hit_test(self, lparam: int) -> int | None:
        """Classifies the screen position packed into LPARAM."""
        point = wintypes.POINT(
            ctypes.c_short(lparam & 0xFFFF).value,
            ctypes.c_short((lparam >> 16) & 0xFFFF).value,
        )
        if not _user32().ScreenToClient(self.hwnd, ctypes.byref(point)):
            return None
        area = geometry.hitTest(self.layout(), point.x, point.y)
        return None if area is None else int(area)

    def _button_message(
        self, message: int, wparam: int, lparam: int
    ) -> int | None:
        """Tracks hover, press, and click state for Qt-painted buttons."""
        area = geometry.HitArea(wparam) if wparam in _BUTTON_AREAS else None
        if message == _WM_NCMOUSEMOVE:
            return self._mouse_move(area, wparam, lparam)
        if message == _WM_NCMOUSELEAVE:
            self._tracking = False
            self._pressed = None
            self._set_hovered(None)
            return None
        if message in (_WM_NCLBUTTONDOWN, _WM_NCLBUTTONDBLCLK):
            if area is None:
                return None
            # Swallowing the press stops Windows from painting legacy buttons.
            self._pressed = area
            self._notify()
            return 0
        if message == _WM_NCLBUTTONUP and self._pressed is not None:
            pressed, self._pressed = self._pressed, None
            if area == pressed:
                self._click(area)
            self._notify()
            return 0
        return None

    def _mouse_move(
        self, area: geometry.HitArea | None, wparam: int, lparam: int
    ) -> int | None:
        """Updates hover state and lets Windows track the caption buttons."""
        self._set_hovered(area)
        if area is None:
            return None
        # Windows 11 opens Snap Layouts over HTMAXBUTTON only when
        # DefWindowProc sees the move. Qt never forwards it there itself.
        return int(
            _user32().DefWindowProcW(self.hwnd, _WM_NCMOUSEMOVE, wparam, lparam)
        )

    def _set_hovered(self, area: geometry.HitArea | None) -> None:
        """Updates the hovered button and requests a non-client leave event."""
        if area is not None and not self._tracking:
            track = _TrackMouseEvent(
                ctypes.sizeof(_TrackMouseEvent),
                _TME_LEAVE | _TME_NONCLIENT,
                self.hwnd,
                0,
            )
            self._tracking = bool(
                _user32().TrackMouseEvent(ctypes.byref(track))
            )
        if area != self._hovered:
            self._hovered = area
            self._notify()

    def _click(self, area: geometry.HitArea) -> None:
        """Posts the system command for a clicked caption button."""
        if area == geometry.HitArea.MINIMIZE:
            command = _SC_MINIMIZE
        elif area == geometry.HitArea.MAXIMIZE:
            command = _SC_RESTORE if self._maximized() else _SC_MAXIMIZE
        else:
            command = _SC_CLOSE
        # Posting avoids re-entering Qt from inside its native event handler.
        _user32().PostMessageW(self.hwnd, _WM_SYSCOMMAND, command, 0)

    def _notify(self) -> None:
        """Calls the change callback while its owner is alive."""
        method = self._changed()
        if method is not None:
            method()

    def close(self) -> None:
        """Restores the standard frame, accepting an already destroyed HWND."""
        if not self.attached:
            return
        self.attached = False
        _logger.debug("Restoring standard frame; HWND=%s", self.hwnd)
        try:
            self._extend_frame(_Margins(0, 0, 0, 0))
            self._frame_changed()
        except OSError:
            # The HWND may already have been destroyed by its owning QWidget.
            _logger.debug(
                "Cannot restore frame during detach; HWND=%s",
                self.hwnd,
                exc_info=True,
            )
