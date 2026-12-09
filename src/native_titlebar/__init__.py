# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Modding Forge

"""Copyright (c) Modding Forge.

Embeds real Qt widgets in the caption of native Windows frames.

Create a QApplication, instantiate NativeWindow or NativeMainWindow, and use
window.titleBar().addWidget(). Only Win32 and DWM are required; importing this
package creates no window.
"""

from native_titlebar import _version
from native_titlebar import colors
from native_titlebar import errors
from native_titlebar import main_window
from native_titlebar import titlebar
from native_titlebar import window

# Keep the package facade while importing modules, as Google style requires.
ButtonColorRole = colors.ButtonColorRole
GUIThreadError = errors.GUIThreadError
NativeMainWindow = main_window.NativeMainWindow
NativeTitleBarError = errors.NativeTitleBarError
NativeWindow = window.NativeWindow
TitleBar = titlebar.TitleBar
UnsupportedPlatformError = errors.UnsupportedPlatformError
__version__ = _version.__version__

__all__ = [
    "ButtonColorRole",
    "GUIThreadError",
    "NativeMainWindow",
    "NativeTitleBarError",
    "NativeWindow",
    "TitleBar",
    "UnsupportedPlatformError",
    "__version__",
]
