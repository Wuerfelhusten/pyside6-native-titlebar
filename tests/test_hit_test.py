# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Modding Forge

"""Copyright (c) Modding Forge.

Checks WM_NCHITTEST classification of caption areas without a window.
"""

import pytest

from native_titlebar import geometry

_AREA = geometry.HitArea


def _layout(*, resize_border: int = 8) -> geometry.CaptionLayout:
    """Returns a 1000x32 caption with three 46-pixel buttons."""
    return geometry.CaptionLayout(
        width=1000,
        height=32,
        resize_border=resize_border,
        buttons=(
            (_AREA.MINIMIZE, geometry.Rect(862, 0, 46, 32)),
            (_AREA.MAXIMIZE, geometry.Rect(908, 0, 46, 32)),
            (_AREA.CLOSE, geometry.Rect(954, 0, 46, 32)),
        ),
        # A widget occupies x 400-500 between two drag regions.
        drag=(geometry.Rect(0, 0, 400, 32), geometry.Rect(500, 0, 362, 32)),
    )


@pytest.mark.parametrize(
    ("x", "y", "expected"),
    [
        (2, 2, _AREA.TOP_LEFT),
        (500, 2, _AREA.TOP),
        (998, 2, _AREA.TOP_RIGHT),
        (100, 16, _AREA.CAPTION),
        (450, 16, _AREA.CLIENT),
        (861, 16, _AREA.CAPTION),
        (862, 16, _AREA.MINIMIZE),
        (930, 16, _AREA.MAXIMIZE),
        (999, 16, _AREA.CLOSE),
        (100, 32, None),
        (-1, 16, None),
        (1000, 16, None),
    ],
)
def test_points_map_to_caption_areas(
    x: int, y: int, expected: geometry.HitArea | None
) -> None:
    """Resize bands win over buttons; content below the caption is Qt's."""
    assert geometry.hitTest(_layout(), x, y) == expected


def test_maximized_windows_have_no_top_resize_band() -> None:
    """Maximized caption tops remain buttons and drag space."""
    layout = _layout(resize_border=0)
    assert geometry.hitTest(layout, 500, 0) == _AREA.CAPTION
    assert geometry.hitTest(layout, 999, 0) == _AREA.CLOSE


def test_hidden_caption_leaves_every_point_to_windows() -> None:
    """A zero-height caption, as in full screen, answers nothing."""
    layout = geometry.CaptionLayout(1000, 0, 8, (), ())
    assert geometry.hitTest(layout, 500, 0) is None
