# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Modding Forge

"""Copyright (c) Modding Forge.

Tests title bar layout space without attaching a native window.
"""

from PySide6 import QtGui
from PySide6 import QtWidgets
import pytest

import native_titlebar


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
    assert len(names) == len(native_titlebar.ButtonColorRole)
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
