# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Modding Forge

"""Copyright (c) Modding Forge.

Provides the Qt content hosted inside the native title bar area.
"""

from __future__ import annotations

import math

from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtWidgets
import shiboken6
import typing_extensions

from native_titlebar import _caption_buttons
from native_titlebar import _colors
from native_titlebar import _qt
from native_titlebar import colors
from native_titlebar import geometry


def _color_property(role: colors.ButtonColorRole) -> QtCore.Property:
    """Exposes one button color role as a Qt property for style sheets."""

    def read(bar: TitleBar) -> QtGui.QColor:
        """Returns the resolved color of the role."""
        return bar.buttonColor(role)

    def write(bar: TitleBar, color: QtGui.QColor) -> None:
        """Overrides the role, as setButtonColor() does."""
        bar.setButtonColor(role, color)

    return QtCore.Property(QtGui.QColor, read, write)


def _title_property(*, inactive: bool) -> QtCore.Property:
    """Exposes one title text color as a Qt property for style sheets."""

    def read(bar: TitleBar) -> QtGui.QColor:
        """Returns the resolved title color."""
        return bar.titleColor(inactive=inactive)

    def write(bar: TitleBar, color: QtGui.QColor) -> None:
        """Overrides the title color, as setTitleColor() does."""
        bar.setTitleColor(color, inactive=inactive)

    return QtCore.Property(QtGui.QColor, read, write)


class TitleBar(QtWidgets.QWidget):
    """A title bar with real Qt controls and optional window icon/title.

    Obtain this widget by calling titleBar() on either native window class.
    Each registered widget and its descendants receive normal Qt input.
    Unoccupied space remains available for native window dragging.

    Style sheets select it as #nativeTitleBar. Background, color, and font
    style the bar and title; every ButtonColorRole is also a QColor property,
    such as qproperty-buttonHoverBackground or qproperty-closeHoverBackground,
    and qproperty-inactiveTitleForeground colors the title of inactive windows.

    Attributes:
        geometryChanged: Emitted when native input regions need recalculation.
        buttonColorsChanged: Emitted when explicit button colors change.
        buttonBackground: Qt property for ButtonColorRole.BACKGROUND.
        buttonForeground: Qt property for ButtonColorRole.FOREGROUND.
        buttonInactiveBackground: Qt property for INACTIVE_BACKGROUND.
        buttonInactiveForeground: Qt property for INACTIVE_FOREGROUND.
        buttonHoverBackground: Qt property for HOVER_BACKGROUND.
        buttonHoverForeground: Qt property for HOVER_FOREGROUND.
        buttonPressedBackground: Qt property for PRESSED_BACKGROUND.
        buttonPressedForeground: Qt property for PRESSED_FOREGROUND.
        closeHoverBackground: Qt property for CLOSE_HOVER_BACKGROUND.
        closeHoverForeground: Qt property for CLOSE_HOVER_FOREGROUND.
        closePressedBackground: Qt property for CLOSE_PRESSED_BACKGROUND.
        closePressedForeground: Qt property for CLOSE_PRESSED_FOREGROUND.
        titleForeground: Qt property for the active title color.
        inactiveTitleForeground: Qt property for the inactive title color.
    """

    geometryChanged = QtCore.Signal()
    buttonColorsChanged = QtCore.Signal()
    _role = colors.ButtonColorRole
    buttonBackground = _color_property(_role.BACKGROUND)
    buttonForeground = _color_property(_role.FOREGROUND)
    buttonInactiveBackground = _color_property(_role.INACTIVE_BACKGROUND)
    buttonInactiveForeground = _color_property(_role.INACTIVE_FOREGROUND)
    buttonHoverBackground = _color_property(_role.HOVER_BACKGROUND)
    buttonHoverForeground = _color_property(_role.HOVER_FOREGROUND)
    buttonPressedBackground = _color_property(_role.PRESSED_BACKGROUND)
    buttonPressedForeground = _color_property(_role.PRESSED_FOREGROUND)
    closeHoverBackground = _color_property(_role.CLOSE_HOVER_BACKGROUND)
    closeHoverForeground = _color_property(_role.CLOSE_HOVER_FOREGROUND)
    closePressedBackground = _color_property(_role.CLOSE_PRESSED_BACKGROUND)
    closePressedForeground = _color_property(_role.CLOSE_PRESSED_FOREGROUND)
    del _role
    titleForeground = _title_property(inactive=False)
    inactiveTitleForeground = _title_property(inactive=True)

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        """Creates the Qt title bar content on the GUI thread.

        Args:
            parent: Owning window or another Qt widget for standalone use.

        Raises:
            GUIThreadError: If called outside the QApplication GUI thread.
        """
        _qt.require_gui_thread()
        super().__init__(parent)
        self.setObjectName("nativeTitleBar")
        self.setAutoFillBackground(True)
        self._widgets: list[QtWidgets.QWidget] = []
        self._button_colors: dict[colors.ButtonColorRole, QtGui.QColor] = {}
        self._native_metrics: tuple[int, int, int] | None = None
        self._native_left = 0
        self._native_right = 138
        self._title_visible = True
        self._icon_visible = True
        self._title_centered = False
        self._title_colors: dict[bool, QtGui.QColor] = {}
        self._padding = (3, 3)
        # Caption buttons sit outside the layout, in the right native inset.
        self._caption = _caption_buttons.CaptionButtons(self.buttonColors, self)
        self.buttonColorsChanged.connect(self._caption.update)
        self._layout = QtWidgets.QHBoxLayout(self)
        self._layout.setSpacing(8)
        self._layout.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.setFixedHeight(32)
        self._update_margins()

    def setButtonColor(
        self, role: colors.ButtonColorRole, color: QtGui.QColor | None
    ) -> None:
        """Overrides one caption color, or restores its default with None.

        Overrides survive palette changes and native window recreation. A copy
        of the color is stored and the buttons repaint immediately. Foreground
        alpha is ignored.

        Args:
            role: Native caption button state and foreground/background role.
            color: Valid QColor override, or None for the palette-based default.

        Raises:
            GUIThreadError: If called outside the QApplication GUI thread.
            TypeError: If role or color has an unsupported type.
            ValueError: If color is an invalid QColor.
        """
        _qt.require_gui_thread()
        self._validate_button_role(role)
        self._validate_button_color(color)
        if self._button_colors.get(role) == color:
            return
        if color is None:
            self._button_colors.pop(role, None)
        else:
            self._button_colors[role] = QtGui.QColor(color)
        self.buttonColorsChanged.emit()

    def buttonColor(self, role: colors.ButtonColorRole) -> QtGui.QColor:
        """Returns a copy of the resolved color, including palette defaults.

        Args:
            role: Native caption button state and foreground/background role.

        Returns:
            The requested color with foreground alpha normalized to opaque.

        Raises:
            GUIThreadError: If called outside the QApplication GUI thread.
            TypeError: If role is not a ButtonColorRole.
        """
        _qt.require_gui_thread()
        self._validate_button_role(role)
        return self.buttonColors()[role]

    def buttonColors(self) -> dict[colors.ButtonColorRole, QtGui.QColor]:
        """Returns independent copies of every resolved button color.

        Defaults follow the current palette. If its active and inactive text
        colors match, inactive symbols use 40 percent foreground contrast.
        Hover/pressed backgrounds blend 8/12 percent toward the foreground.
        The close button defaults to the Windows red with a white symbol.
        Overrides take precedence. These colors affect only the caption
        buttons, not the Qt title text, icon, or title bar background.

        Raises:
            GUIThreadError: If called outside the QApplication GUI thread.
        """
        _qt.require_gui_thread()
        return _colors.resolve(self.palette(), self._button_colors)

    def resetButtonColors(self) -> None:
        """Removes all overrides and resumes palette-based button colors.

        Raises:
            GUIThreadError: If called outside the QApplication GUI thread.
        """
        _qt.require_gui_thread()
        if self._button_colors:
            self._button_colors.clear()
            self.buttonColorsChanged.emit()

    @staticmethod
    def _validate_button_role(role: object) -> None:
        """Rejects strings and unrelated enums before changing native state."""
        if not isinstance(role, colors.ButtonColorRole):
            msg = "role must be a ButtonColorRole."
            raise TypeError(msg)

    @staticmethod
    def _validate_button_color(color: object) -> None:
        """Rejects unsupported values and invalid QColor objects."""
        if color is not None:
            if not isinstance(color, QtGui.QColor):
                msg = "color must be a QColor or None."
                raise TypeError(msg)
            if not color.isValid():
                msg = "color must be a valid QColor."
                raise ValueError(msg)

    def widgets(self) -> tuple[QtWidgets.QWidget, ...]:
        """Returns registered, live controls still parented to this title bar.

        Raises:
            GUIThreadError: If called outside the QApplication GUI thread.
        """
        _qt.require_gui_thread()
        self._widgets = [
            widget
            for widget in self._widgets
            if shiboken6.isValid(widget) and widget.parentWidget() is self
        ]
        return tuple(self._widgets)

    def addWidget(
        self,
        widget: QtWidgets.QWidget,
        stretch: int = 0,
        alignment: QtCore.Qt.AlignmentFlag | None = None,
    ) -> None:
        """Adds an existing widget and transfers its Qt ownership here.

        Args:
            widget: A live QWidget. Container widgets may hold child controls.
            stretch: Nonnegative horizontal layout stretch factor.
            alignment: Optional Qt alignment inside the assigned layout cell.

        Raises:
            GUIThreadError: If called outside the QApplication GUI thread.
            ValueError: If widget is already registered, deleted, an ancestor,
                or stretch is negative.
            TypeError: If widget is not a QWidget.
        """
        self.insertWidget(-1, widget, stretch, alignment)

    def insertWidget(
        self,
        index: int,
        widget: QtWidgets.QWidget,
        stretch: int = 0,
        alignment: QtCore.Qt.AlignmentFlag | None = None,
    ) -> None:
        """Inserts an existing widget and transfers its Qt ownership here.

        Args:
            index: Layout position, counting widgets and stretches from the
                left. A negative index appends, like addWidget().
            widget: A live QWidget. Container widgets may hold child controls.
            stretch: Nonnegative horizontal layout stretch factor.
            alignment: Optional Qt alignment inside the assigned layout cell.

        Raises:
            GUIThreadError: If called outside the QApplication GUI thread.
            ValueError: If widget is already registered, deleted, an ancestor,
                stretch is negative, or index is past the end of the layout.
            TypeError: If widget is not a QWidget.
        """
        _qt.require_gui_thread()
        if index > self._layout.count():
            msg = "index is past the end of the title bar layout."
            raise ValueError(msg)
        _qt.require_widget(widget)
        if not shiboken6.isValid(widget):
            msg = "Cannot add a deleted widget."
            raise ValueError(msg)
        if widget is self or widget.isAncestorOf(self):
            msg = "A title bar cannot contain itself or an ancestor."
            raise ValueError(msg)
        if widget in self.widgets():
            msg = "Widget is already in this title bar."
            raise ValueError(msg)
        if stretch < 0:
            msg = "stretch must be nonnegative."
            raise ValueError(msg)
        self._widgets.append(widget)
        self._layout.insertWidget(
            index,
            widget,
            stretch,
            QtCore.Qt.AlignmentFlag(0) if alignment is None else alignment,
        )
        widget.installEventFilter(self)
        self.geometryChanged.emit()

    def removeWidget(self, widget: QtWidgets.QWidget) -> None:
        """Removes and hides a control without deleting it.

        Args:
            widget: A currently registered widget. It keeps this Qt parent until
                the caller reparents it or adds it to another layout.

        Raises:
            GUIThreadError: If called outside the QApplication GUI thread.
            ValueError: If widget is not currently registered.
        """
        _qt.require_gui_thread()
        if widget not in self.widgets():
            msg = "Widget is not registered in this title bar."
            raise ValueError(msg)
        self._widgets.remove(widget)
        self._layout.removeWidget(widget)
        widget.removeEventFilter(self)
        widget.hide()
        self.geometryChanged.emit()
        self.update()

    def addStretch(self, stretch: int = 1) -> None:
        """Adds draggable flexible space to the layout.

        Args:
            stretch: Nonnegative horizontal layout stretch factor.

        Raises:
            GUIThreadError: If called outside the QApplication GUI thread.
            ValueError: If stretch is negative.
        """
        _qt.require_gui_thread()
        if stretch < 0:
            msg = "stretch must be nonnegative."
            raise ValueError(msg)
        self._layout.addStretch(stretch)
        self.geometryChanged.emit()

    # Qt's toggled(bool) signal passes its value positionally.
    def setTitleVisible(self, visible: bool) -> None:  # noqa: FBT001
        """Shows or hides the painted title, without changing windowTitle().

        A hidden title also releases its reserved space on the left, so
        controls can start next to the icon or the native left edge.

        Args:
            visible: Whether Qt should paint the window title in the title bar.

        Raises:
            GUIThreadError: If called outside the QApplication GUI thread.
        """
        _qt.require_gui_thread()
        self._title_visible = visible
        self._update_margins()
        self.update()

    # Qt's toggled(bool) signal passes its value positionally.
    def setIconVisible(self, visible: bool) -> None:  # noqa: FBT001
        """Shows or hides the painted icon, without changing windowIcon().

        Args:
            visible: Whether Qt should paint the window icon in the title bar.

        Raises:
            GUIThreadError: If called outside the QApplication GUI thread.
        """
        _qt.require_gui_thread()
        self._icon_visible = visible
        self._update_margins()
        self.update()

    def setTitleAlignment(self, alignment: QtCore.Qt.AlignmentFlag) -> None:
        """Paints the title at the left edge or centered in the title bar.

        A centered title releases the left layout space like a hidden title,
        so controls can start next to the icon. It stays centered in the
        window where possible, moves aside for controls, and is elided when
        space runs out.

        Args:
            alignment: Qt.AlignmentFlag.AlignLeft or AlignHCenter.

        Raises:
            GUIThreadError: If called outside the QApplication GUI thread.
            ValueError: If the alignment is neither left nor centered.
        """
        _qt.require_gui_thread()
        horizontal = alignment & QtCore.Qt.AlignmentFlag.AlignHorizontal_Mask
        if horizontal not in (
            QtCore.Qt.AlignmentFlag.AlignLeft,
            QtCore.Qt.AlignmentFlag.AlignHCenter,
        ):
            msg = "alignment must be AlignLeft or AlignHCenter."
            raise ValueError(msg)
        self._title_centered = (
            horizontal == QtCore.Qt.AlignmentFlag.AlignHCenter
        )
        self._update_margins()
        self.update()

    def titleAlignment(self) -> QtCore.Qt.AlignmentFlag:
        """Returns AlignLeft or AlignHCenter for the painted title.

        Raises:
            GUIThreadError: If called outside the QApplication GUI thread.
        """
        _qt.require_gui_thread()
        if self._title_centered:
            return QtCore.Qt.AlignmentFlag.AlignHCenter
        return QtCore.Qt.AlignmentFlag.AlignLeft

    def setTitleColor(
        self, color: QtGui.QColor | None, *, inactive: bool = False
    ) -> None:
        """Overrides the title color, or restores the palette with None.

        Without an override, the title uses QPalette.WindowText of the
        active or inactive color group. Style sheets can set the same colors
        through qproperty-titleForeground and qproperty-inactiveTitleForeground.

        Args:
            color: Valid QColor override, or None for the palette default.
            inactive: Whether the color applies while the window is inactive.

        Raises:
            GUIThreadError: If called outside the QApplication GUI thread.
            TypeError: If color has an unsupported type.
            ValueError: If color is an invalid QColor.
        """
        _qt.require_gui_thread()
        self._validate_button_color(color)
        if color is None:
            self._title_colors.pop(inactive, None)
        else:
            self._title_colors[inactive] = QtGui.QColor(color)
        self.update()

    def titleColor(self, *, inactive: bool = False) -> QtGui.QColor:
        """Returns a copy of the resolved title color.

        Args:
            inactive: Whether to return the color for inactive windows.

        Raises:
            GUIThreadError: If called outside the QApplication GUI thread.
        """
        _qt.require_gui_thread()
        override = self._title_colors.get(inactive)
        if override is not None:
            return QtGui.QColor(override)
        group = (
            QtGui.QPalette.ColorGroup.Inactive
            if inactive
            else QtGui.QPalette.ColorGroup.Active
        )
        return self.palette().color(group, QtGui.QPalette.ColorRole.WindowText)

    def setVerticalPadding(self, top: int, bottom: int) -> None:
        """Sets the space above and below the title bar controls.

        The default of 3 pixels suits buttons and inputs. Use 0 for controls
        that fill the whole caption height, such as a QMenuBar.

        Args:
            top: Nonnegative logical pixels above the controls.
            bottom: Nonnegative logical pixels below the controls.

        Raises:
            GUIThreadError: If called outside the QApplication GUI thread.
            ValueError: If either value is negative.
        """
        _qt.require_gui_thread()
        if top < 0 or bottom < 0:
            msg = "Vertical padding must be nonnegative."
            raise ValueError(msg)
        self._padding = (top, bottom)
        self._update_margins()

    def verticalPadding(self) -> tuple[int, int]:
        """Returns the top and bottom padding around title bar controls.

        Raises:
            GUIThreadError: If called outside the QApplication GUI thread.
        """
        _qt.require_gui_thread()
        return self._padding

    def setNativeMetrics(
        self, height: int, left: int, right: int, scale: float
    ) -> None:
        """Applies physical-pixel metrics with the Qt scale factor.

        Args:
            height: Native title bar height in physical pixels.
            left: Native left inset in physical pixels.
            right: Native right inset in physical pixels.
            scale: Positive Qt device pixel ratio for the owning window.
        """
        metrics = (
            math.ceil(height / scale),
            math.ceil(left / scale),
            math.ceil(right / scale),
        )
        if metrics == self._native_metrics:
            return
        self._native_metrics = metrics
        self._native_left, self._native_right = metrics[1:]
        self.setFixedHeight(metrics[0])
        self._update_margins()
        self._place_caption()
        self.update()

    def setCaptionState(self, state: geometry.CaptionState) -> None:
        """Applies caption button state reported by the Win32 frame.

        Args:
            state: Visible buttons and their pointer states.
        """
        self._caption.setState(state)

    def _place_caption(self) -> None:
        """Keeps the caption buttons in the right native inset."""
        self._caption.setGeometry(
            self.width() - self._native_right,
            0,
            self._native_right,
            self.height(),
        )

    def _update_margins(self) -> None:
        """Reserves left space only for the painted caption content."""
        right = self._native_right + 12
        if self._title_visible and not self._title_centered:
            # Symmetric space keeps a single control centered in the window.
            left = right = max(self._native_left + 12, right)
        elif self._icon_visible:
            left = self._native_left + 8 + 16 + 8
        else:
            left = self._native_left + 8
        top, bottom = self._padding
        self._layout.setContentsMargins(left, top, right, bottom)
        self._layout.activate()

    def _title_bounds(self) -> tuple[int, int]:
        """Returns the free logical x range for the title text."""
        left = self._native_left + 8 + (24 if self._icon_visible else 0)
        right = self.width() - self._native_right - 12
        center = self.width() // 2
        for widget in self.widgets():
            if widget.isHidden():
                continue
            geo = widget.geometry()
            if self._title_centered and geo.center().x() < center:
                left = max(left, geo.x() + geo.width() + 12)
            else:
                right = min(right, geo.x() - 12)
        return left, right

    def _title_rect(self, text: str) -> tuple[QtCore.QRect, str]:
        """Returns where to paint the title and its elided text."""
        left, right = self._title_bounds()
        metrics = self.fontMetrics()
        elided = metrics.elidedText(
            text, QtCore.Qt.TextElideMode.ElideRight, max(0, right - left)
        )
        width = min(metrics.horizontalAdvance(elided), max(0, right - left))
        x = left
        if self._title_centered:
            x = min(max(self.width() // 2 - width // 2, left), right - width)
        return QtCore.QRect(x, 0, width, self.height()), elided

    @typing_extensions.override
    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        """Paints the Qt-owned title and icon beside native caption buttons."""
        super().paintEvent(event)
        window = self.window()
        with QtGui.QPainter(self) as painter:
            if self._icon_visible:
                icon = window.windowIcon()
                if icon.isNull():
                    icon = self.style().standardIcon(
                        QtWidgets.QStyle.StandardPixmap.SP_TitleBarMenuButton
                    )
                icon.paint(
                    painter,
                    QtCore.QRect(
                        self._native_left + 8, (self.height() - 16) // 2, 16, 16
                    ),
                )
            if not self._title_visible:
                return
            rect, text = self._title_rect(window.windowTitle())
            if rect.width() <= 0 or not text:
                return
            painter.setPen(
                self.titleColor(inactive=not window.isActiveWindow())
            )
            painter.drawText(
                rect,
                QtCore.Qt.AlignmentFlag.AlignLeft
                | QtCore.Qt.AlignmentFlag.AlignVCenter
                | QtCore.Qt.TextFlag.TextSingleLine,
                text,
            )

    def interactiveRectangles(self, scale: float) -> list[geometry.Rect]:
        """Returns visible exclusions in window-relative physical pixels.

        Args:
            scale: Positive Qt device pixel ratio for the owning window.

        Returns:
            Physical rectangles enclosing visible registered Qt controls.
        """
        result = []
        for widget in self.widgets():
            if widget.isHidden():
                continue
            position = widget.mapTo(self.window(), QtCore.QPoint(0, 0))
            result.append(
                geometry.physicalRect(
                    position.x(),
                    position.y(),
                    widget.width(),
                    widget.height(),
                    scale,
                )
            )
        return result

    @typing_extensions.override
    def event(self, event: QtCore.QEvent) -> bool:
        """Schedules input region updates when this widget changes."""
        result = super().event(event)
        if event.type() == QtCore.QEvent.Type.Resize:
            self._place_caption()
        if event.type() in (
            QtCore.QEvent.Type.LayoutRequest,
            QtCore.QEvent.Type.Resize,
            QtCore.QEvent.Type.PaletteChange,
            QtCore.QEvent.Type.ChildRemoved,
        ):
            self.update()
            self.geometryChanged.emit()
        return result

    @typing_extensions.override
    def eventFilter(
        self, watched: QtCore.QObject, event: QtCore.QEvent
    ) -> bool:
        """Observes embedded widget geometry without consuming its input."""
        if event.type() in (
            QtCore.QEvent.Type.Move,
            QtCore.QEvent.Type.Resize,
            QtCore.QEvent.Type.Show,
            QtCore.QEvent.Type.Hide,
            QtCore.QEvent.Type.LayoutRequest,
            QtCore.QEvent.Type.ParentChange,
        ):
            self.update()
            self.geometryChanged.emit()
        return super().eventFilter(watched, event)
