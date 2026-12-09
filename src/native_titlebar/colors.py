# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Modding Forge

"""Copyright (c) Modding Forge.

Defines the color roles supported by the caption buttons.
"""

import enum


class ButtonColorRole(enum.Enum):
    """Identifies a caption button color for TitleBar.setButtonColor().

    The first eight roles apply to all three caption buttons. Hover and
    pressed states of the close button use the CLOSE_ roles instead, which
    default to the Windows red. Background colors support transparency;
    alpha in foreground colors is ignored.

    Attributes:
        BACKGROUND: Background while the window is active.
        FOREGROUND: Symbol color while the window is active.
        INACTIVE_BACKGROUND: Background while the window is inactive.
        INACTIVE_FOREGROUND: Symbol color while the window is inactive.
        HOVER_BACKGROUND: Background under the pointer.
        HOVER_FOREGROUND: Symbol color under the pointer.
        PRESSED_BACKGROUND: Background while a button is pressed.
        PRESSED_FOREGROUND: Symbol color while a button is pressed.
        CLOSE_HOVER_BACKGROUND: Close button background under the pointer.
        CLOSE_HOVER_FOREGROUND: Close button symbol under the pointer.
        CLOSE_PRESSED_BACKGROUND: Close button background while pressed.
        CLOSE_PRESSED_FOREGROUND: Close button symbol while pressed.
    """

    BACKGROUND = "button_background_color"
    FOREGROUND = "button_foreground_color"
    INACTIVE_BACKGROUND = "button_inactive_background_color"
    INACTIVE_FOREGROUND = "button_inactive_foreground_color"
    HOVER_BACKGROUND = "button_hover_background_color"
    HOVER_FOREGROUND = "button_hover_foreground_color"
    PRESSED_BACKGROUND = "button_pressed_background_color"
    PRESSED_FOREGROUND = "button_pressed_foreground_color"
    CLOSE_HOVER_BACKGROUND = "close_hover_background_color"
    CLOSE_HOVER_FOREGROUND = "close_hover_foreground_color"
    CLOSE_PRESSED_BACKGROUND = "close_pressed_background_color"
    CLOSE_PRESSED_FOREGROUND = "close_pressed_foreground_color"
