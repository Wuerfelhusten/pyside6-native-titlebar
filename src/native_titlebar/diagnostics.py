# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Modding Forge

"""Copyright (c) Modding Forge.

Reports the execution environment without creating a Qt window.
"""

import platform
import struct
import sys

import PySide6
from PySide6 import QtCore

from native_titlebar import _version
from native_titlebar import errors
from native_titlebar import reports
from native_titlebar.platform import windows


def environmentReport() -> reports.EnvironmentReport:
    """Collects JSON-safe package, OS, and platform support information.

    Returns:
        A mapping of versions, architecture, the Windows build, whether this
        platform supports native windows, and the reason if it does not.
    """
    report: reports.EnvironmentReport = {
        "library": _version.__version__,
        "python": platform.python_version(),
        "python_bits": struct.calcsize("P") * 8,
        "platform": sys.platform,
        "os": platform.platform(),
        "pyside6": PySide6.__version__,
        "qt": QtCore.qVersion(),
        "windows_build": (
            sys.getwindowsversion().build if sys.platform == "win32" else None
        ),
        "supported": True,
        "error": None,
    }
    try:
        windows.requireSupportedWindows()
    except errors.UnsupportedPlatformError as exc:
        report["supported"] = False
        report["error"] = str(exc)
    return report
