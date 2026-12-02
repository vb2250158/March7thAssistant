"""Desktop fallback must never consume another application's pixels."""
import ast
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


def load_screenshot(monkeypatch, *, background=True, foreground=101):
    from module.automation import screenshot as module
    from module.automation import input_base
    monkeypatch.setattr(module, "cfg", SimpleNamespace(game_title_name="game", use_background_screenshot=background))
    monkeypatch.setattr(module, "get_control_backend", lambda config: "local")
    monkeypatch.setattr(input_base, "background_enabled", lambda config: False)
    screenshot = type("IsolatedScreenshot", (module.Screenshot,), {})
    monkeypatch.setattr(module, "Screenshot", screenshot)
    window = SimpleNamespace(_hWnd=101)
    screenshot.get_window = Mock(return_value=window)
    screenshot.get_window_region = Mock(return_value=(20, 30, 1920, 1080))
    screenshot.get_window_real_resolution = Mock(return_value=(1920, 1080))
    screenshot.capture_window_background = Mock(return_value=None)
    screenshot.capture_screen_with_mss = Mock(return_value=object())
    win32gui = SimpleNamespace(GetForegroundWindow=Mock(return_value=foreground),
                               IsIconic=Mock(return_value=False))
    monkeypatch.setitem(sys.modules, "win32gui", win32gui)
    return screenshot, win32gui


@pytest.mark.parametrize("background", [True, False])
def test_occluded_window_does_not_capture_desktop(monkeypatch, background):
    screenshot, _ = load_screenshot(monkeypatch, background=background, foreground=202)
    assert screenshot.take_screenshot("game") is False
    screenshot.capture_screen_with_mss.assert_not_called()


def test_background_capture_succeeds_without_foreground(monkeypatch):
    screenshot, gui = load_screenshot(monkeypatch, foreground=202)
    native_frame = object()
    screenshot.capture_window_background.return_value = native_frame
    assert screenshot.take_screenshot("game")[0] is native_frame
    gui.GetForegroundWindow.assert_not_called()
    screenshot.capture_screen_with_mss.assert_not_called()


def test_foreground_desktop_fallback_remains_available(monkeypatch):
    screenshot, _ = load_screenshot(monkeypatch)
    assert screenshot.take_screenshot("game") is not False
    screenshot.capture_screen_with_mss.assert_called_once()


def test_focus_change_during_capture_discards_desktop_frame(monkeypatch):
    screenshot, gui = load_screenshot(monkeypatch)
    gui.GetForegroundWindow.side_effect = [101, 202]
    assert screenshot.take_screenshot("game") is False


def test_minimized_window_does_not_capture_desktop(monkeypatch):
    screenshot, gui = load_screenshot(monkeypatch)
    gui.IsIconic.return_value = True
    assert screenshot.take_screenshot("game") is False
    screenshot.capture_screen_with_mss.assert_not_called()
