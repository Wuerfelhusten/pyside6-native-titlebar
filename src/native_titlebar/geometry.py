# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Modding Forge

"""Copyright (c) Modding Forge.

Calculates half-open physical-pixel rectangles and native hit-test results.
"""

from collections.abc import Iterable
import dataclasses
import enum
import math


@dataclasses.dataclass(frozen=True)
class Rect:
    """An immutable rectangle with exclusive right and bottom edges.

    Attributes:
        x: Left coordinate in physical pixels, possibly negative.
        y: Top coordinate in physical pixels, possibly negative.
        width: Nonnegative width in physical pixels.
        height: Nonnegative height in physical pixels.
    """

    x: int
    y: int
    width: int
    height: int

    def __post_init__(self) -> None:
        """Rejects negative rectangle dimensions."""
        if self.width < 0 or self.height < 0:
            msg = "Rectangle dimensions must be nonnegative."
            raise ValueError(msg)

    def right(self) -> int:
        """Returns the exclusive right edge."""
        return self.x + self.width

    def bottom(self) -> int:
        """Returns the exclusive bottom edge."""
        return self.y + self.height

    def contains(self, x: int, y: int) -> bool:
        """Returns whether a point lies inside the half-open rectangle."""
        return self.x <= x < self.right() and self.y <= y < self.bottom()

    def subtract(self, other: "Rect") -> list["Rect"]:
        """Returns disjoint pieces of this rectangle outside another rectangle.

        Args:
            other: The rectangle to exclude.

        Returns:
            Nonempty rectangles whose union is self minus other.
        """
        if self.width == 0 or self.height == 0:
            return []
        left, top = max(self.x, other.x), max(self.y, other.y)
        right = min(self.right(), other.right())
        bottom = min(self.bottom(), other.bottom())
        if right <= left or bottom <= top:
            return [self]
        pieces = [
            Rect(self.x, self.y, self.width, top - self.y),
            Rect(self.x, bottom, self.width, self.bottom() - bottom),
            Rect(self.x, top, left - self.x, bottom - top),
            Rect(right, top, self.right() - right, bottom - top),
        ]
        return [piece for piece in pieces if piece.width and piece.height]


def physicalRect(
    x: float, y: float, width: float, height: float, scale: float
) -> Rect:
    """Rounds a logical exclusion outward to protect fractional-DPI edges.

    Args:
        x: Logical left coordinate.
        y: Logical top coordinate.
        width: Nonnegative logical width.
        height: Nonnegative logical height.
        scale: Finite, positive device pixel ratio.

    Returns:
        The smallest integer rectangle enclosing the scaled input.

    Raises:
        ValueError: If coordinates are nonfinite, dimensions are negative, or
            scale is not positive and finite.
    """
    if not all(math.isfinite(value) for value in (x, y, width, height, scale)):
        msg = "Rectangle coordinates and scale must be finite."
        raise ValueError(msg)
    if width < 0 or height < 0 or scale <= 0:
        msg = "Dimensions must be nonnegative and scale positive."
        raise ValueError(msg)
    left, top = math.floor(x * scale), math.floor(y * scale)
    return Rect(
        left,
        top,
        math.ceil((x + width) * scale) - left if width else 0,
        math.ceil((y + height) * scale) - top if height else 0,
    )


def dragRectangles(bounds: Rect, exclusions: Iterable[Rect]) -> list[Rect]:
    """Subtracts interactive controls from the available title bar area.

    Args:
        bounds: Available native title bar area, excluding caption controls.
        exclusions: Interactive areas, which may overlap or extend past bounds.

    Returns:
        Disjoint nonempty rectangles that remain draggable.
    """
    regions = [bounds] if bounds.width and bounds.height else []
    for exclusion in exclusions:
        remaining = []
        for region in regions:
            remaining.extend(region.subtract(exclusion))
        regions = remaining
    return regions


class HitArea(enum.IntEnum):
    """Win32 WM_NCHITTEST results reported for title bar areas.

    Attributes:
        CLIENT: Ordinary Qt input, including title bar widgets.
        CAPTION: Draggable caption space.
        MINIMIZE: Minimize caption button.
        MAXIMIZE: Maximize or restore caption button; enables Snap Layouts.
        TOP: Top resize border.
        TOP_LEFT: Top-left resize corner.
        TOP_RIGHT: Top-right resize corner.
        CLOSE: Close caption button.
    """

    CLIENT = 1
    CAPTION = 2
    MINIMIZE = 8
    MAXIMIZE = 9
    TOP = 12
    TOP_LEFT = 13
    TOP_RIGHT = 14
    CLOSE = 20


@dataclasses.dataclass(frozen=True)
class CaptionLayout:
    """Physical caption geometry used to answer WM_NCHITTEST.

    Attributes:
        width: Client width in physical pixels.
        height: Caption height in physical pixels; zero disables the caption.
        resize_border: Top resize band height; zero while maximized.
        buttons: Caption buttons and their client-relative rectangles.
        drag: Draggable client-relative rectangles.
    """

    width: int
    height: int
    resize_border: int
    buttons: tuple[tuple[HitArea, Rect], ...]
    drag: tuple[Rect, ...]


@dataclasses.dataclass(frozen=True)
class CaptionState:
    """Caption button presentation reported to the Qt title bar.

    Attributes:
        buttons: Visible caption buttons from left to right.
        hovered: Button under the pointer, or None.
        pressed: Button holding a pending click, or None.
        maximized: Whether the maximize button shows the restore glyph.
    """

    buttons: tuple[HitArea, ...] = ()
    hovered: HitArea | None = None
    pressed: HitArea | None = None
    maximized: bool = False


def hitTest(layout: CaptionLayout, x: int, y: int) -> HitArea | None:
    """Classifies a client-relative point inside the caption.

    Args:
        layout: Current physical caption geometry.
        x: Client-relative horizontal position in physical pixels.
        y: Client-relative vertical position in physical pixels.

    Returns:
        The caption area, or None to leave the point to Windows' default
        handling, such as native borders and content below the caption.
    """
    if not 0 <= x < layout.width or not 0 <= y < layout.height:
        return None
    border = layout.resize_border
    if y < border:
        if x < border:
            return HitArea.TOP_LEFT
        return HitArea.TOP_RIGHT if x >= layout.width - border else HitArea.TOP
    button = next(
        (area for area, rect in layout.buttons if rect.contains(x, y)), None
    )
    if button is not None:
        return button
    if any(rect.contains(x, y) for rect in layout.drag):
        return HitArea.CAPTION
    return HitArea.CLIENT
