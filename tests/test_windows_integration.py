# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Modding Forge

"""Copyright (c) Modding Forge.

Runs real HWND tests on a Windows desktop session.
"""

from collections.abc import Iterator
import ctypes
from ctypes import wintypes
import sys
import threading
from typing import cast

from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtTest
from PySide6 import QtWidgets
import pytest
import shiboken6

import native_titlebar
from native_titlebar import geometry

# These integration tests inspect the Qt/WinRT boundary and inject native
# failures. Keeping that boundary private avoids exposing a test-only API.
# pylint: disable=protected-access

pytestmark = [
    pytest.mark.windows,
    pytest.mark.skipif(
        sys.platform != "win32", reason="Requires real Windows HWNDs"
    ),
]


@pytest.fixture(name="app", scope="module")
def _app() -> QtWidgets.QApplication:
    """Keeps one QApplication alive for the complete integration test module."""
    application = QtWidgets.QApplication.instance()
    if application is None:
        application = QtWidgets.QApplication([])
    assert isinstance(application, QtWidgets.QApplication)
    application.setQuitOnLastWindowClosed(False)
    return application


@pytest.fixture(
    name="window",
    params=[native_titlebar.NativeWindow, native_titlebar.NativeMainWindow],
    ids=["widget", "main_window"],
)
def _window(
    app: QtWidgets.QApplication,
    request: pytest.FixtureRequest,
) -> Iterator[native_titlebar.NativeWindow | native_titlebar.NativeMainWindow]:
    """Yields a visible native window and deletes it after each test."""
    del app  # The fixture dependency keeps QApplication alive during the test.
    window_type = cast(
        "type[native_titlebar.NativeWindow | native_titlebar.NativeMainWindow]",
        request.param,
    )
    window = window_type()
    window.setWindowTitle("Native Titlebar — Automated Test")
    window.resize(900, 400)
    window.show()
    QtTest.QTest.qWait(80)
    yield window
    window.close()
    window.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(
        None, QtCore.QEvent.Type.DeferredDelete
    )


def _settle() -> None:
    """Lets queued layout, paint, and native synchronization events run."""
    QtTest.QTest.qWait(60)


def _hit_test(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
    x: int,
    y: int,
) -> int:
    """Sends WM_NCHITTEST at physical client coordinates to the real HWND."""
    api = ctypes.WinDLL("user32", use_last_error=True)
    api.ClientToScreen.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.POINT),
    ]
    api.ClientToScreen.restype = wintypes.BOOL
    api.SendMessageW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    api.SendMessageW.restype = ctypes.c_ssize_t
    point = wintypes.POINT(x, y)
    hwnd = int(window.winId())
    assert api.ClientToScreen(hwnd, ctypes.byref(point))
    return int(
        api.SendMessageW(
            hwnd, 0x0084, 0, (point.x & 0xFFFF) | ((point.y & 0xFFFF) << 16)
        )
    )


def _send(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
    message: int,
    wparam: int,
) -> int:
    """Sends a window message with a zero LPARAM through Qt's window proc."""
    api = ctypes.WinDLL("user32", use_last_error=True)
    api.SendMessageW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    api.SendMessageW.restype = ctypes.c_ssize_t
    return int(api.SendMessageW(int(window.winId()), message, wparam, 0))


def _client_top(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> int:
    """Returns the screen y coordinate of the client area's top edge."""
    api = ctypes.WinDLL("user32", use_last_error=True)
    api.ClientToScreen.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.POINT),
    ]
    api.ClientToScreen.restype = wintypes.BOOL
    point = wintypes.POINT(0, 0)
    assert api.ClientToScreen(int(window.winId()), ctypes.byref(point))
    return int(point.y)


def _top_border(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> int:
    """Returns the visible Windows 11 border kept above the client area."""
    frame = window._integration._backend
    assert frame is not None
    return 0 if window.isMaximized() else frame._visible_border()


def _fail_metrics() -> tuple[int, int, int, int]:
    """Simulates failure while reading native caption metrics."""
    msg = "simulated native failure"
    raise OSError(msg)


def test_caption_moves_into_client_area_of_the_only_visible_root(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Keeps native frame styles while the client area starts at the top."""
    info = window.diagnostics()
    assert info["visible_top_level_count"] == 1
    assert info["has_native_caption"]
    assert info["has_system_menu"]
    assert info["has_resize_border"]
    assert not info["children"]
    assert _client_top(window) == info["window_rect"][1] + _top_border(window)
    assert info["last_error"] is None


def test_caption_buttons_report_native_hit_areas(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Reports buttons, top resize band, and caption to Windows."""
    info = window.diagnostics()
    width = info["client_size"][0]
    height = info["titlebar_height_px"]
    button = info["insets_px"][1] // 3
    middle = height // 2
    assert _hit_test(window, width - button // 2, middle) == 20  # HTCLOSE
    assert _hit_test(window, width - button * 3 // 2, middle) == 9  # HTMAX
    assert _hit_test(window, width - button * 5 // 2, middle) == 8  # HTMIN
    assert _hit_test(window, width // 3, 1) == 12  # HTTOP
    assert _hit_test(window, width // 3, middle) == 2  # HTCAPTION
    assert _hit_test(window, width // 3, height + 20) == 1  # HTCLIENT


class _TitleBarInfoEx(
    ctypes.Structure
):  # pylint: disable=too-few-public-methods
    """Win32 TITLEBARINFOEX, as Snap Layouts reads it."""

    _fields_ = (
        ("cbSize", wintypes.DWORD),
        ("rcTitleBar", wintypes.RECT),
        ("rgstate", wintypes.DWORD * 6),
        ("rgrect", wintypes.RECT * 6),
    )


def test_title_bar_info_reports_painted_buttons(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Snap Layouts finds the maximize button where Qt paints it."""
    api = ctypes.WinDLL("user32", use_last_error=True)
    api.SendMessageW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        ctypes.POINTER(_TitleBarInfoEx),
    ]
    api.SendMessageW.restype = ctypes.c_ssize_t
    for maximized in (False, True):
        if maximized:
            window.showMaximized()
            _settle()
        info = _TitleBarInfoEx(ctypes.sizeof(_TitleBarInfoEx))
        api.SendMessageW(int(window.winId()), 0x033F, 0, ctypes.byref(info))
        diagnostics = window.diagnostics()
        width = diagnostics["client_size"][0]
        height = diagnostics["titlebar_height_px"]
        button = diagnostics["insets_px"][1] // 3
        top = _client_top(window)
        rect = info.rgrect[3]  # Maximize
        assert rect.bottom - rect.top == height
        assert rect.right - rect.left == button
        assert rect.top == top
        assert info.rcTitleBar.bottom - info.rcTitleBar.top == height
        assert info.rgrect[5].right - info.rgrect[5].left == button
        assert rect.right == info.rgrect[5].left
        assert width > 0
    window.showNormal()
    _settle()


def test_caption_buttons_track_hover_and_click(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Forwards hover and press state, and clicks minimize the window."""
    area = geometry.HitArea
    frame = window._integration._backend
    assert frame is not None
    caption = window.titleBar()._caption
    assert caption.state().buttons == (area.MINIMIZE, area.MAXIMIZE, area.CLOSE)
    # The real pointer is elsewhere, so Windows may post a leave right away.
    # Check the frame synchronously; the painted state follows one sync later.
    # DefWindowProc also receives the move, which opens Snap Layouts.
    _send(window, 0x00A0, area.MAXIMIZE)  # WM_NCMOUSEMOVE
    assert frame.captionState().hovered == area.MAXIMIZE
    window._integration.sync_safely()
    assert caption.state().hovered == area.MAXIMIZE
    _send(window, 0x02A2, 0)  # WM_NCMOUSELEAVE
    assert frame.captionState().hovered is None
    assert _send(window, 0x00A1, area.MINIMIZE) == 0  # WM_NCLBUTTONDOWN
    assert frame.captionState().pressed == area.MINIMIZE
    assert _send(window, 0x00A2, area.MINIMIZE) == 0  # WM_NCLBUTTONUP
    assert frame.captionState().pressed is None
    _settle()
    assert window.isMinimized()
    window.showNormal()
    _settle()


def test_global_style_sheet_fonts_keep_caption_glyphs(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """A theme's * { font-family } must not replace the icon glyph font."""
    # Equal active and inactive colors keep focus changes out of the images.
    role = native_titlebar.ButtonColorRole
    bar = window.titleBar()
    bar.setButtonColor(
        role.INACTIVE_BACKGROUND, bar.buttonColor(role.BACKGROUND)
    )
    bar.setButtonColor(
        role.INACTIVE_FOREGROUND, bar.buttonColor(role.FOREGROUND)
    )
    _settle()
    caption = bar._caption
    before = caption.grab().toImage()
    window.setStyleSheet("* { font-family: 'Courier New'; font-size: 24pt; }")
    _settle()
    try:
        assert caption.grab().toImage() == before
    finally:
        window.setStyleSheet("")


def test_close_hover_paints_its_own_color_role(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Paints the close hover from CLOSE_HOVER_BACKGROUND, not the red."""
    bar = window.titleBar()
    bar.setStyleSheet(
        "#nativeTitleBar { qproperty-closeHoverBackground: #2255aa; }"
    )
    bar.ensurePolished()
    _send(window, 0x00A0, int(geometry.HitArea.CLOSE))  # WM_NCMOUSEMOVE
    window._integration.sync_safely()
    image = bar.grab().toImage()
    pixel = image.pixelColor(image.width() - 2, int(image.height() * 0.2))
    assert pixel.name() == "#2255aa"
    _send(window, 0x02A2, 0)  # WM_NCMOUSELEAVE


def test_painted_buttons_use_resolved_background(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Paints the caption button background from the resolved colors."""
    role = native_titlebar.ButtonColorRole
    bar = window.titleBar()
    for item in (role.BACKGROUND, role.INACTIVE_BACKGROUND):
        bar.setButtonColor(item, QtGui.QColor("#336699"))
    _settle()
    image = bar.grab().toImage()
    pixel = image.pixelColor(image.width() - 2, int(image.height() * 0.2))
    assert pixel.name() == "#336699"


def test_resize_recenters_widget_and_updates_native_input_regions(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Checks layout and native hit testing while resizing programmatically."""
    button = QtWidgets.QPushButton("Test")
    button.setFixedWidth(150)
    window.titleBar().addWidget(button)
    clicks = []
    button.clicked.connect(lambda: clicks.append(True))
    for width in (900, 1200, 700):
        window.resize(width, 400)
        _settle()
        assert abs(button.geometry().center().x() - window.width() / 2) <= 1
        info = window.diagnostics()
        rect = info["interactive_rectangles_px"][0]
        assert (
            _hit_test(
                window,
                rect["x"] + rect["width"] // 2,
                rect["y"] + rect["height"] // 2,
            )
            == 1
        )
        assert _hit_test(window, 30, 16) == 2  # HTCAPTION outside controls
        QtTest.QTest.mouseClick(button, QtCore.Qt.MouseButton.LeftButton)
    assert len(clicks) == 3


def test_line_edit_focus_and_input(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Checks that a title bar input receives normal Qt focus and key events."""
    edit = QtWidgets.QLineEdit()
    window.titleBar().addWidget(edit)
    _settle()
    edit.setFocus()
    QtTest.QTest.keyClicks(edit, "native title bar")
    assert edit.text() == "native title bar"
    rect = window.diagnostics()["interactive_rectangles_px"][0]
    assert (
        _hit_test(window, rect["x"] + rect["width"] // 2, rect["y"] + 10) == 1
    )


def test_hidden_removed_and_deleted_widgets_no_longer_exclude_drag_area(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Exercises hide, remove, and deferred Qt destruction on one title bar."""
    button = QtWidgets.QPushButton("Hide me")
    window.titleBar().addWidget(button)
    _settle()
    button.hide()
    _settle()
    assert not window.diagnostics()["interactive_rectangles_px"]
    button.show()
    _settle()
    assert len(window.diagnostics()["interactive_rectangles_px"]) == 1
    window.titleBar().removeWidget(button)
    _settle()
    assert not window.diagnostics()["interactive_rectangles_px"]
    second = QtWidgets.QPushButton("Delete me")
    window.titleBar().addWidget(second)
    second.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(
        None, QtCore.QEvent.Type.DeferredDelete
    )
    _settle()
    assert not window.diagnostics()["interactive_rectangles_px"]


def test_palette_matches_native_buttons_and_hover_contrast_after_theme_changes(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Checks native button colors and contrast in dark and light palettes."""
    for background, text in (
        ("#202020", "#ffffff"),
        ("#f4f4f4", "#161616"),
        ("#000000", "#ffffff"),
    ):
        palette = QtGui.QPalette(window.palette())
        palette.setColor(
            QtGui.QPalette.ColorRole.Window, QtGui.QColor(background)
        )
        palette.setColor(
            QtGui.QPalette.ColorRole.WindowText, QtGui.QColor(text)
        )
        window.setPalette(palette)
        _settle()
        role = native_titlebar.ButtonColorRole
        resolved = window.titleBar().buttonColors()
        assert resolved[role.BACKGROUND].name() == background
        normal_lightness = QtGui.QColor(background).lightnessF()
        hover_lightness = resolved[role.HOVER_BACKGROUND].lightnessF()
        pressed_lightness = resolved[role.PRESSED_BACKGROUND].lightnessF()
        if normal_lightness < 0.5:
            assert normal_lightness < hover_lightness < pressed_lightness
        else:
            assert normal_lightness > hover_lightness > pressed_lightness
        for item in (role.HOVER_FOREGROUND, role.PRESSED_FOREGROUND):
            assert resolved[item].name() == text
        inactive_lightness = resolved[role.INACTIVE_FOREGROUND].lightnessF()
        text_lightness = QtGui.QColor(text).lightnessF()
        assert abs(inactive_lightness - normal_lightness) < abs(
            text_lightness - normal_lightness
        )
        assert window.diagnostics()["last_error"] is None


def test_button_color_overrides_survive_theme_changes_and_reopening(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Checks all native state colors and override lifetime on real HWNDs."""
    role = native_titlebar.ButtonColorRole
    expected = {
        item: QtGui.QColor(index * 20, 100, 150)
        for index, item in enumerate(role)
    }
    title_bar = window.titleBar()
    for item, color in expected.items():
        title_bar.setButtonColor(item, color)
    palette = QtGui.QPalette(window.palette())
    palette.setColor(QtGui.QPalette.ColorRole.Window, QtGui.QColor("white"))
    palette.setColor(QtGui.QPalette.ColorRole.WindowText, QtGui.QColor("black"))
    window.setPalette(palette)
    _settle()
    window.close()
    window.show()
    _settle()
    for item, color in expected.items():
        assert title_bar.buttonColor(item) == color
    assert window.lastError() is None


def test_button_colors_reset_to_current_theme_and_validate_inputs(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Checks reset semantics, defensive copies, and rejected invalid values."""
    title_bar = window.titleBar()
    role = native_titlebar.ButtonColorRole
    signals = QtTest.QSignalSpy(title_bar.buttonColorsChanged)
    chosen = QtGui.QColor("#12abef")
    title_bar.setButtonColor(role.FOREGROUND, chosen)
    title_bar.setButtonColor(role.FOREGROUND, QtGui.QColor(chosen))
    assert signals.count() == 1
    chosen.setRed(255)
    returned = title_bar.buttonColor(role.FOREGROUND)
    returned.setRed(255)
    snapshot = title_bar.buttonColors()
    snapshot[role.FOREGROUND].setRed(255)
    assert title_bar.buttonColor(role.FOREGROUND).name() == "#12abef"
    with pytest.raises(ValueError, match="valid QColor"):
        title_bar.setButtonColor(role.FOREGROUND, QtGui.QColor())
    with pytest.raises(TypeError, match="ButtonColorRole"):
        title_bar.setButtonColor("foreground", chosen)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="QColor or None"):
        title_bar.setButtonColor(role.FOREGROUND, "red")  # type: ignore[arg-type]
    assert signals.count() == 1
    palette = QtGui.QPalette(window.palette())
    palette.setColor(QtGui.QPalette.ColorRole.Window, QtGui.QColor("#202020"))
    palette.setColor(QtGui.QPalette.ColorRole.WindowText, QtGui.QColor("white"))
    window.setPalette(palette)
    title_bar.setButtonColor(role.INACTIVE_FOREGROUND, QtGui.QColor("#abcdef"))
    title_bar.setButtonColor(role.FOREGROUND, None)
    assert title_bar.buttonColor(role.FOREGROUND).name() == "#ffffff"
    assert title_bar.buttonColor(role.INACTIVE_FOREGROUND).name() == "#abcdef"
    title_bar.resetButtonColors()
    title_bar.resetButtonColors()
    assert signals.count() == 4
    assert title_bar.buttonColor(role.INACTIVE_FOREGROUND).name() == "#797979"


def test_button_color_api_requires_the_gui_thread(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Rejects worker-thread color access before it can touch the QWidget."""
    title_bar = window.titleBar()
    role = native_titlebar.ButtonColorRole.FOREGROUND
    failures: list[str] = []

    def access_colors() -> None:
        """Exercises setters and getters from a non-GUI thread."""
        for operation in (
            lambda: title_bar.setButtonColor(role, QtGui.QColor("red")),
            lambda: title_bar.buttonColor(role),
            title_bar.buttonColors,
            title_bar.resetButtonColors,
        ):
            try:
                operation()
            except native_titlebar.GUIThreadError as exc:
                failures.append(str(exc))

    worker = threading.Thread(target=access_colors)
    worker.start()
    worker.join(timeout=5)
    assert not worker.is_alive()
    assert len(failures) == 4


def test_maximize_restore_and_central_widget_ownership(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Checks maximized layout and ownership transfer through the Qt API."""
    replacement = QtWidgets.QWidget()
    window.setCentralWidget(replacement)
    window.showMaximized()
    _settle()
    assert window.isMaximized()
    assert replacement.geometry().top() == window.titleBar().height()
    assert replacement.geometry().bottom() == window.height() - 1
    window.showNormal()
    _settle()
    assert not window.isMaximized()
    assert window.takeCentralWidget() is replacement
    assert replacement.parent() is None
    replacement.deleteLater()


def test_two_independent_windows_and_close_reopen(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Checks independent native handles and reattachment after reopening."""
    other = type(window)()
    other.show()
    _settle()
    assert int(other.winId()) != int(window.winId())
    other.close()
    other.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(
        None, QtCore.QEvent.Type.DeferredDelete
    )
    window.close()
    window.show()
    _settle()
    assert window.diagnostics()["last_error"] is None
    assert window._integration._backend is not None
    assert window._integration._backend.attached
    top = window.diagnostics()["window_rect"][1]
    assert _client_top(window) == top + _top_border(window)


def test_native_event_accepts_pointer_and_integer_messages(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Answers caption messages through both nativeEvent argument forms."""
    message = wintypes.MSG()
    message.hWnd = int(window.winId())
    message.message = 0x00A1  # WM_NCLBUTTONDOWN
    message.wParam = int(geometry.HitArea.CLOSE)
    # Exercise Qt's actual pointer wrapper and its stub-declared integer form.
    for pointer in (
        shiboken6.VoidPtr(ctypes.addressof(message)),
        ctypes.addressof(message),
    ):
        assert window.nativeEvent(
            QtCore.QByteArray(b"windows_generic_MSG"), pointer
        ) == (True, 0)
    _send(window, 0x02A2, 0)  # WM_NCMOUSELEAVE clears the pending press.
    message.message = 0x0002  # WM_DESTROY is left to Qt.
    assert window.nativeEvent(
        QtCore.QByteArray(b"windows_generic_MSG"),
        shiboken6.VoidPtr(ctypes.addressof(message)),
    ) != (True, 0)


def test_removed_titlebar_controls_can_be_reused(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Checks that removing and reusing controls preserves Qt ownership."""
    button = QtWidgets.QPushButton("Reusable")
    window.titleBar().addWidget(button)
    _settle()
    assert window.titleBar().widgets() == (button,)
    window.titleBar().removeWidget(button)
    assert button.isHidden()
    assert button.parentWidget() is window.titleBar()
    window.titleBar().addWidget(button)
    button.show()
    _settle()
    assert len(window.diagnostics()["interactive_rectangles_px"]) == 1


def test_reparented_controls_stop_excluding_native_drag_regions(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Checks that moving a control out of the title bar restores dragging."""
    button = QtWidgets.QPushButton("Move")
    window.titleBar().addWidget(button)
    _settle()
    button.setParent(window.centralWidget())
    button.show()
    _settle()
    assert not window.titleBar().widgets()
    assert not window.diagnostics()["interactive_rectangles_px"]


def test_invalid_ownership_does_not_disrupt_existing_widgets(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Checks rejection of cycles and duplicate ownership without data loss."""
    button = QtWidgets.QPushButton("Keep")
    window.titleBar().addWidget(button)
    for invalid, message in (
        (window, "cannot contain itself or an ancestor"),
        (window.titleBar(), "cannot contain itself or an ancestor"),
        (button, "already in this title bar"),
    ):
        with pytest.raises(ValueError, match=message):
            window.titleBar().addWidget(invalid)
    with pytest.raises(ValueError, match="cannot be central widgets"):
        window.setCentralWidget(window.titleBar())
    _settle()
    assert window.titleBar().widgets() == (button,)
    assert window.lastError() is None


def test_tall_caption_survives_close_and_reopen(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Uses actual caption metrics before and after reopening the window."""
    standard_height = window.titleBar().height()
    window.setTallTitleBar()
    _settle()
    tall_height = window.titleBar().height()
    assert tall_height > standard_height
    window.close()
    window.show()
    _settle()
    assert window.titleBar().height() == tall_height
    window.setTallTitleBar(False)
    _settle()
    assert window.titleBar().height() == standard_height


def test_widget_mutation_from_worker_thread_is_rejected(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Checks GUI-thread enforcement before Qt ownership can be changed."""
    button = QtWidgets.QPushButton("GUI-owned")
    failures = []

    def mutate() -> None:
        """Attempts a forbidden mutation and records the public exception."""
        try:
            window.titleBar().addWidget(button)
        except native_titlebar.GUIThreadError as exc:
            failures.append(str(exc))

    worker = threading.Thread(target=mutate)
    worker.start()
    worker.join(timeout=5)
    assert not worker.is_alive()
    assert len(failures) == 1
    assert not window.titleBar().widgets()
    button.deleteLater()


def test_deleted_central_content_can_be_replaced(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Checks replacement after Qt has destroyed the previous content widget."""
    old = window.centralWidget()
    assert old is not None
    old.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(
        None, QtCore.QEvent.Type.DeferredDelete
    )
    assert window.centralWidget() is None
    replacement = QtWidgets.QWidget()
    window.setCentralWidget(replacement)
    _settle()
    assert window.centralWidget() is replacement


def test_fullscreen_restores_titlebar_and_input_regions(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
) -> None:
    """Checks title bar visibility and hit testing after leaving full screen."""
    button = QtWidgets.QPushButton("Restore")
    window.titleBar().addWidget(button)
    window.showFullScreen()
    _settle()
    assert window.titleBar().isHidden()
    assert not window.diagnostics()["drag_rectangles_px"]
    window.showNormal()
    _settle()
    assert not window.titleBar().isHidden()
    rect = window.diagnostics()["interactive_rectangles_px"][0]
    assert (
        _hit_test(window, rect["x"] + rect["width"] // 2, rect["y"] + 10) == 1
    )


def test_async_failure_is_signaled_and_cleared_after_recovery(
    window: native_titlebar.NativeWindow | native_titlebar.NativeMainWindow,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Injects an OSError at the Qt/Win32 boundary and then restores it."""
    failures: list[str] = []
    window.integrationError.connect(failures.append)
    assert window._integration._backend is not None
    original = window._integration._backend.metrics

    monkeypatch.setattr(window._integration._backend, "metrics", _fail_metrics)
    window._integration.sync_safely()
    assert window.lastError() == "simulated native failure"
    assert failures == [window.lastError()]
    monkeypatch.setattr(window._integration._backend, "metrics", original)
    window._integration.sync_safely()
    assert window.lastError() is None


@pytest.mark.parametrize(
    "window",
    [native_titlebar.NativeMainWindow],
    indirect=True,
    ids=["main_window"],
)
class TestMainWindow:
    """Exercises Qt main-window features alongside native caption controls."""

    def test_menu_toolbar_dock_and_status_layout(
        self,
        window: native_titlebar.NativeMainWindow,
    ) -> None:
        """Keeps all standard components below the native title bar."""
        assert isinstance(window, QtWidgets.QMainWindow)
        editor = QtWidgets.QTextEdit()
        window.setCentralWidget(editor)
        menu = window.menuBar().addMenu("File")
        action = menu.addAction("Write")
        action.triggered.connect(lambda: editor.setPlainText("Action works"))
        toolbar = QtWidgets.QToolBar("Tools")
        toolbar.addAction(action)
        window.addToolBar(toolbar)
        dock = QtWidgets.QDockWidget("Outline")
        dock.setWidget(QtWidgets.QLabel("Item"))
        window.addDockWidget(QtCore.Qt.DockWidgetArea.LeftDockWidgetArea, dock)
        status = window.statusBar()
        status.showMessage("Ready")
        for width in (900, 1200, 700):
            window.resize(width, 500)
            _settle()
            assert window.titleBar().geometry() == QtCore.QRect(
                0,
                0,
                window.width(),
                window.titleBar().height(),
            )
            for widget in (window.menuBar(), toolbar, dock, editor, status):
                assert widget.geometry().top() >= window.titleBar().height()
            assert editor.y() >= toolbar.geometry().bottom()
            assert editor.geometry().bottom() < status.y()
        action.trigger()
        assert editor.toPlainText() == "Action works"
        assert window.lastError() is None

    def test_menu_replacement_keeps_titlebar(
        self,
        window: native_titlebar.NativeMainWindow,
    ) -> None:
        """Allows standard and custom menus without replacing captions."""
        original_titlebar = window.titleBar()
        menu = QtWidgets.QMenuBar()
        menu.addMenu("File")
        window.setMenuBar(menu)
        _settle()
        assert window.menuBar() is menu
        custom = QtWidgets.QLabel("Custom menu")
        custom.setFixedHeight(40)
        window.setMenuWidget(custom)
        _settle()
        assert window.menuWidget() is custom
        assert custom.y() == window.titleBar().height()
        assert window.titleBar() is original_titlebar
        assert not window.titleBar().isHidden()
        replacement = window.menuBar()
        replacement.addMenu("Edit")
        _settle()
        assert window.menuWidget() is replacement
        assert replacement.y() == window.titleBar().height()
        assert window.diagnostics()["last_error"] is None

    def test_dock_and_toolbar_state_round_trip(
        self,
        window: native_titlebar.NativeMainWindow,
    ) -> None:
        """Saves and restores the layout of real dock widgets and toolbars."""
        dock = QtWidgets.QDockWidget("Outline")
        dock.setObjectName("outline")
        dock.setWidget(QtWidgets.QLabel("Item"))
        window.addDockWidget(QtCore.Qt.DockWidgetArea.LeftDockWidgetArea, dock)
        toolbar = QtWidgets.QToolBar("Tools")
        toolbar.setObjectName("tools")
        toolbar.addAction("Action")
        window.addToolBar(toolbar)
        _settle()
        state = window.saveState()
        window.addDockWidget(QtCore.Qt.DockWidgetArea.RightDockWidgetArea, dock)
        window.addToolBar(QtCore.Qt.ToolBarArea.BottomToolBarArea, toolbar)
        _settle()
        assert window.restoreState(state)
        _settle()
        assert (
            window.dockWidgetArea(dock)
            == QtCore.Qt.DockWidgetArea.LeftDockWidgetArea
        )
        assert (
            window.toolBarArea(toolbar) == QtCore.Qt.ToolBarArea.TopToolBarArea
        )
        assert dock.y() >= window.titleBar().height()
        assert window.lastError() is None

    def test_custom_margins_survive_caption_and_fullscreen_changes(
        self,
        window: native_titlebar.NativeMainWindow,
    ) -> None:
        """Adds caption space to application margins without accumulating it."""
        window.setContentsMargins(5, 7, 9, 11)
        window.setContentsMargins(QtCore.QMargins(5, 7, 9, 11))
        for tall in (True, False):
            window.setTallTitleBar(tall)
            _settle()
            height = window.titleBar().height()
            assert window.contentsMargins() == QtCore.QMargins(
                5,
                7 + height,
                9,
                11,
            )
            content = window.centralWidget()
            assert content is not None
            assert content.y() == height + 7
            window.showFullScreen()
            _settle()
            assert window.contentsMargins() == QtCore.QMargins(5, 7, 9, 11)
            window.showNormal()
            _settle()
            assert window.contentsMargins().top() == height + 7
            assert window.titleBar().y() == 0

    def test_central_replacement_and_removal_delete_previous_content(
        self,
        window: native_titlebar.NativeMainWindow,
    ) -> None:
        """Keeps native QMainWindow ownership on replacement and removal."""
        original = window.centralWidget()
        assert original is not None
        replacement = QtWidgets.QLabel("New content")
        window.setCentralWidget(replacement)
        _settle()
        assert not shiboken6.isValid(original)
        window.setCentralWidget(replacement)
        _settle()
        assert shiboken6.isValid(replacement)
        assert window.centralWidget() is replacement
        window.setCentralWidget(None)
        _settle()
        assert not shiboken6.isValid(replacement)
        assert window.centralWidget() is None
        assert window.takeCentralWidget() is None
        assert not window.titleBar().isHidden()
