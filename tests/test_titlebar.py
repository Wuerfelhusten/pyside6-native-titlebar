# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Modding Forge

"""Copyright (c) Modding Forge.

Tests title bar layout space without attaching a native window.
"""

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
