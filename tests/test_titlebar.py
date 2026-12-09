# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Modding Forge

"""Copyright (c) Modding Forge.

Tests title bar layout space without attaching a native window.
"""

from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtWidgets
import pytest

import native_titlebar

# Title placement is internal paint geometry without a public getter.
# pylint: disable=protected-access


@pytest.fixture(name="bar")
def _bar() -> native_titlebar.TitleBar:
    """Returns a standalone title bar with Windows 11 caption metrics."""
    if QtWidgets.QApplication.instance() is None:
        QtWidgets.QApplication([])
    bar = native_titlebar.TitleBar()
    bar.resize(900, 32)
    bar.setNativeMetrics(32, 0, 138, 1.0)
    return bar


@pytest.mark.parametrize(
    ("title", "icon", "left"),
    [
        (True, True, 150),
        (True, False, 150),
        (False, True, 32),
        (False, False, 8),
    ],
)
def test_left_margin_reserves_only_visible_caption_content(
    bar: native_titlebar.TitleBar, *, title: bool, icon: bool, left: int
) -> None:
    """Hidden title and icon release their reserved left layout space."""
    bar.setTitleVisible(title)
    bar.setIconVisible(icon)
    layout = bar.layout()
    assert layout is not None
    margins = layout.contentsMargins()
    assert (margins.left(), margins.right()) == (left, 150)


def test_style_sheet_properties_set_button_colors(
    bar: native_titlebar.TitleBar,
) -> None:
    """Every color role can be styled through a qproperty in a style sheet."""
    role = native_titlebar.ButtonColorRole
    bar.setStyleSheet(
        "#nativeTitleBar {"
        " qproperty-buttonHoverBackground: #404040;"
        " qproperty-buttonInactiveForeground: #808080;"
        " qproperty-closeHoverBackground: #2255aa;"
        " qproperty-closePressedForeground: #ffff00;"
        "}"
    )
    bar.ensurePolished()
    assert bar.buttonColor(role.HOVER_BACKGROUND).name() == "#404040"
    assert bar.buttonColor(role.INACTIVE_FOREGROUND).name() == "#808080"
    assert bar.buttonColor(role.CLOSE_HOVER_BACKGROUND).name() == "#2255aa"
    assert bar.buttonColor(role.CLOSE_PRESSED_FOREGROUND).name() == "#ffff00"
    assert bar.property("closeHoverBackground") == QtGui.QColor("#2255aa")


def test_every_color_role_has_a_qt_property(
    bar: native_titlebar.TitleBar,
) -> None:
    """Properties read and write the same color as the role API."""
    meta = bar.metaObject()
    names = {
        meta.property(index).name()
        for index in range(meta.propertyOffset(), meta.propertyCount())
    }
    # One property per color role, plus the active and inactive title colors.
    assert len(names) == len(native_titlebar.ButtonColorRole) + 2
    bar.setProperty("buttonPressedBackground", QtGui.QColor("#123456"))
    role = native_titlebar.ButtonColorRole.PRESSED_BACKGROUND
    assert bar.buttonColor(role).name() == "#123456"


def test_restoring_title_restores_symmetric_margins(
    bar: native_titlebar.TitleBar,
) -> None:
    """Showing the title again keeps a single control centered."""
    bar.setTitleVisible(False)
    bar.setTitleVisible(True)
    layout = bar.layout()
    assert layout is not None
    margins = layout.contentsMargins()
    assert (margins.left(), margins.right()) == (150, 150)


def test_insert_widget_places_controls_by_layout_index(
    bar: native_titlebar.TitleBar,
) -> None:
    """insertWidget() puts a control in front without bypassing registration."""
    first = QtWidgets.QPushButton("First")
    menu = QtWidgets.QMenuBar()
    bar.addWidget(first)
    bar.insertWidget(0, menu, 1)
    layout = bar.layout()
    assert layout is not None
    item = layout.itemAt(0)
    assert item is not None
    assert item.widget() is menu
    assert set(bar.widgets()) == {first, menu}
    with pytest.raises(ValueError, match="past the end"):
        bar.insertWidget(5, QtWidgets.QPushButton("Late"))
    with pytest.raises(ValueError, match="already in this title bar"):
        bar.insertWidget(0, menu)


def test_vertical_padding_survives_metric_changes(
    bar: native_titlebar.TitleBar,
) -> None:
    """Padding applies to the layout and is kept when native metrics change."""
    bar.setVerticalPadding(0, 1)
    bar.setNativeMetrics(48, 0, 138, 1.0)
    layout = bar.layout()
    assert layout is not None
    margins = layout.contentsMargins()
    assert (margins.top(), margins.bottom()) == (0, 1)
    assert bar.verticalPadding() == (0, 1)
    with pytest.raises(ValueError, match="nonnegative"):
        bar.setVerticalPadding(-1, 0)


def test_centered_title_releases_left_space_and_centers(
    bar: native_titlebar.TitleBar,
) -> None:
    """A centered title sits in the middle and frees space for controls."""
    bar.setWindowTitle("Centered title")
    bar.setTitleAlignment(QtCore.Qt.AlignmentFlag.AlignHCenter)
    assert bar.titleAlignment() == QtCore.Qt.AlignmentFlag.AlignHCenter
    layout = bar.layout()
    assert layout is not None
    assert layout.contentsMargins().left() == 32
    rect, text = bar._title_rect(bar.windowTitle())
    assert text == "Centered title"
    assert abs(rect.center().x() - bar.width() // 2) <= 1
    with pytest.raises(ValueError, match="AlignLeft or AlignHCenter"):
        bar.setTitleAlignment(QtCore.Qt.AlignmentFlag.AlignRight)


def test_centered_title_avoids_controls_and_elides(
    bar: native_titlebar.TitleBar,
) -> None:
    """Controls left of center push the title right; space limits elide it."""
    menu = QtWidgets.QMenuBar()
    menu.setFixedWidth(420)
    bar.insertWidget(0, menu, 1, QtCore.Qt.AlignmentFlag.AlignLeft)
    bar.setTitleAlignment(QtCore.Qt.AlignmentFlag.AlignHCenter)
    bar.show()
    layout = bar.layout()
    assert layout is not None
    layout.activate()
    title = "A rather long window title that cannot fit beside the menu"
    rect, text = bar._title_rect(title)
    assert rect.left() >= menu.geometry().right() + 12
    assert rect.right() <= bar.width() - 138 - 12
    assert text != title
    assert text.endswith("…")
    bar.hide()


def test_title_colors_follow_overrides_and_style_sheets(
    bar: native_titlebar.TitleBar,
) -> None:
    """Inactive titles can differ even when a style sheet sets one color."""
    bar.setStyleSheet(
        "#nativeTitleBar { color: #eeeeee;"
        " qproperty-inactiveTitleForeground: #777777; }"
    )
    bar.ensurePolished()
    assert bar.titleColor().name() == "#eeeeee"
    assert bar.titleColor(inactive=True).name() == "#777777"
    bar.setTitleColor(QtGui.QColor("#ff8800"))
    assert bar.titleColor().name() == "#ff8800"
    bar.setTitleColor(None)
    assert bar.titleColor().name() == "#eeeeee"
