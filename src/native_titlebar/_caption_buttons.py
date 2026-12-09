# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Modding Forge

"""Copyright (c) Modding Forge.

Paints the minimize, maximize, and close buttons in Windows 11 style.

Input never reaches this widget: Windows reports the buttons through
WM_NCHITTEST, and the Win32 frame forwards hover and press state.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtWidgets
import typing_extensions

from native_titlebar import colors
from native_titlebar import geometry

if TYPE_CHECKING:
    from collections.abc import Callable
    from collections.abc import Mapping

_GLYPH_FONTS = ["Segoe Fluent Icons", "Segoe MDL2 Assets"]
_GLYPHS = {
    geometry.HitArea.MINIMIZE: "",
    geometry.HitArea.MAXIMIZE: "",
    geometry.HitArea.CLOSE: "",
}
_RESTORE_GLYPH = ""


class CaptionButtons(QtWidgets.QWidget):
    """Paints caption buttons from state reported by the Win32 frame."""

    def __init__(
        self,
        resolve_colors: Callable[
            [], Mapping[colors.ButtonColorRole, QtGui.QColor]
        ],
        parent: QtWidgets.QWidget,
    ) -> None:
        """Creates transparent-for-input button painting.

        Args:
            resolve_colors: Returns every resolved button color role.
            parent: Owning title bar.
        """
        super().__init__(parent)
        self._resolve_colors = resolve_colors
        self._state = geometry.CaptionState()
        self.setAttribute(
            QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents
        )
        self.setAccessibleName("Window controls")
        # Painted directly, so style sheet rules such as * { font-family }
        # cannot replace the icon font with one lacking these glyphs.
        self._glyph_font = QtGui.QFont()
        self._glyph_font.setFamilies(_GLYPH_FONTS)
        self._glyph_font.setPixelSize(10)

    def state(self) -> geometry.CaptionState:
        """Returns the painted caption state."""
        return self._state

    def setState(self, state: geometry.CaptionState) -> None:
        """Repaints when the buttons or their pointer states change.

        Args:
            state: Current caption state from the Win32 frame.
        """
        if state != self._state:
            self._state = state
            self.update()

    def _colors_for(
        self,
        area: geometry.HitArea,
        palette: Mapping[colors.ButtonColorRole, QtGui.QColor],
    ) -> tuple[QtGui.QColor, QtGui.QColor]:
        """Returns the background and foreground for one button."""
        role = colors.ButtonColorRole
        hovered = self._state.hovered == area
        pressed = hovered and self._state.pressed == area
        if area == geometry.HitArea.CLOSE and pressed:
            return (
                palette[role.CLOSE_PRESSED_BACKGROUND],
                palette[role.CLOSE_PRESSED_FOREGROUND],
            )
        if area == geometry.HitArea.CLOSE and hovered:
            return (
                palette[role.CLOSE_HOVER_BACKGROUND],
                palette[role.CLOSE_HOVER_FOREGROUND],
            )
        if pressed:
            return (
                palette[role.PRESSED_BACKGROUND],
                palette[role.PRESSED_FOREGROUND],
            )
        if hovered:
            return (
                palette[role.HOVER_BACKGROUND],
                palette[role.HOVER_FOREGROUND],
            )
        if self.window().isActiveWindow():
            return palette[role.BACKGROUND], palette[role.FOREGROUND]
        return (
            palette[role.INACTIVE_BACKGROUND],
            palette[role.INACTIVE_FOREGROUND],
        )

    @typing_extensions.override
    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        """Paints each button background and its Segoe glyph."""
        del event  # The whole widget is repainted.
        buttons = self._state.buttons
        if not buttons:
            return
        palette = self._resolve_colors()
        width = self.width() / len(buttons)
        with QtGui.QPainter(self) as painter:
            painter.setFont(self._glyph_font)
            for index, area in enumerate(buttons):
                rect = QtCore.QRectF(index * width, 0, width, self.height())
                background, foreground = self._colors_for(area, palette)
                painter.fillRect(rect, background)
                painter.setPen(foreground)
                glyph = (
                    _RESTORE_GLYPH
                    if area == geometry.HitArea.MAXIMIZE
                    and self._state.maximized
                    else _GLYPHS[area]
                )
                painter.drawText(
                    rect, QtCore.Qt.AlignmentFlag.AlignCenter, glyph
                )
