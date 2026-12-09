# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Modding Forge

"""Copyright (c) Modding Forge.

Checks installation failures without creating native windows.
"""

import json
import subprocess
import sys
import textwrap

import pytest

import native_titlebar
from native_titlebar import __main__
from native_titlebar import diagnostics
from native_titlebar.platform import windows


def test_environment_report_is_json_safe() -> None:
    """Checks that the report serializes and names the library version."""
    report = diagnostics.environmentReport()
    assert report["library"] == native_titlebar.__version__
    assert report["supported"] is (sys.platform == "win32")
    assert json.loads(json.dumps(report)) == report


def test_unsupported_platform_raises_specific_public_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Checks the public error type when Windows APIs are unavailable."""
    monkeypatch.setattr(sys, "platform", "linux")
    with pytest.raises(native_titlebar.UnsupportedPlatformError):
        windows.requireSupportedWindows()


def test_cli_returns_failure_and_actionable_json(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Checks the failure exit code and machine-readable reason."""
    monkeypatch.setattr(sys, "platform", "linux")
    assert __main__.main(["--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["supported"] is False
    assert "Windows 10 1809" in report["error"]


def test_import_and_version_do_not_load_win32_frame_apis() -> None:
    """Checks import side effects in a fresh interpreter."""
    # Run a fixed snippet with this interpreter, without a shell.
    result = subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-c",
            textwrap.dedent("""\
                import native_titlebar
                from native_titlebar.platform import windows

                assert windows._user32.cache_info().currsize == 0
                assert windows._dwmapi.cache_info().currsize == 0
                print(native_titlebar.__version__)
            """),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.stdout.strip() == native_titlebar.__version__


def test_native_window_requires_qapplication_before_touching_hwnd() -> None:
    """Checks that missing QApplication raises before any native GUI work."""
    # Run a fixed snippet with this interpreter, without a shell.
    result = subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-c",
            textwrap.dedent("""\
                import native_titlebar

                for window_type in (
                    native_titlebar.NativeWindow,
                    native_titlebar.NativeMainWindow,
                ):
                    try:
                        window_type()
                    except native_titlebar.GUIThreadError:
                        print("rejected")
            """),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.stdout.splitlines() == ["rejected", "rejected"]
