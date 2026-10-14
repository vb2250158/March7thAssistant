"""Execute game startup with fake controllers, without importing GUI/OCR services."""
import ast
from collections import deque
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


def load_startup(*, observed=True, navigation_error=None):
    source = Path(__file__).resolve().parents[2] / "tasks/game/__init__.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                 and node.name in {"start", "start_game"}]
    controller = SimpleNamespace(
        switch_to_game=Mock(return_value=True), check_resolution=Mock(), stop_game=Mock(),
    )
    screen = SimpleNamespace(
        get_current_screen=Mock(return_value=observed),
        change_to=Mock(side_effect=navigation_error),
    )
    log = SimpleNamespace(hr=Mock(), error=Mock())
    class LoginTimeout(RuntimeError):
        pass
    namespace = {
        "cfg": SimpleNamespace(cloud_game_enable=False, auto_set_game_path_enable=False,
                               update_via_launcher=False),
        "StarRailController": Mock(return_value=controller), "log": log,
        "screen": screen, "time": SimpleNamespace(sleep=Mock()),
        "wait_until": lambda condition, timeout: bool(condition()),
        "CloudGameLoginTimeoutError": LoginTimeout,
        "GameClientOutdatedError": type("GameClientOutdatedError", (RuntimeError,), {}),
    }
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), "exec"), namespace)
    return namespace, controller, screen, log


def test_recognized_title_page_is_navigated_to_home_before_success():
    game, controller, screen, log = load_startup()
    game["start"]()
    screen.change_to.assert_called_once_with("main")
    controller.stop_game.assert_not_called()
    assert log.hr.call_args_list[-1].args == ("完成", 2)


def test_unreachable_home_fails_after_bounded_native_retries():
    game, controller, screen, log = load_startup(navigation_error=RuntimeError("home unreachable"))
    with pytest.raises(RuntimeError, match="home unreachable"):
        game["start"]()
    assert controller.stop_game.call_count == 3
    assert screen.change_to.call_count == 3
    assert not any(call.args == ("完成", 2) for call in log.hr.call_args_list)


def test_exhausted_recognition_timeouts_do_not_emit_success():
    game, controller, screen, log = load_startup(observed=False)
    with pytest.raises(TimeoutError):
        game["start"]()
    assert controller.stop_game.call_count == 3
    screen.change_to.assert_not_called()
    assert not any(call.args == ("完成", 2) for call in log.hr.call_args_list)


def test_transient_unknown_screen_recovers_without_extra_restarts():
    game, controller, screen, log = load_startup()
    screen.get_current_screen.side_effect = [False, True]
    game["start_game"]()
    assert controller.stop_game.call_count == 1
    screen.change_to.assert_called_once_with("main")


def test_login_handoff_exception_preserves_client_and_does_not_retry():
    game, controller, screen, log = load_startup()
    controller.check_resolution.side_effect = game["CloudGameLoginTimeoutError"]("login required")
    with pytest.raises(game["CloudGameLoginTimeoutError"]):
        game["start_game"]()
    controller.stop_game.assert_not_called()
    assert controller.switch_to_game.call_count == 1


def load_native_navigation(initial_screen):
    root = Path(__file__).resolve().parents[2]
    source = root / "module/screen/screen.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    screen_class = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                        and node.name == "Screen")
    # Execute the real navigation methods and graph, replacing only screenshot
    # acquisition and physical actions. A display name must fail this contract.
    methods = [node for node in screen_class.body if isinstance(node, ast.FunctionDef)
               and node.name in {"find_shortest_path", "get_name", "change_to", "_navigate_through_path", "log_and_raise"}]
    contract_class = ast.ClassDef(name="NativeNavigation", bases=[], keywords=[], body=methods,
                                 decorator_list=[])
    namespace = {"deque": deque, "green": lambda value: value,
                 "cfg": SimpleNamespace(cloud_game_enable=False)}
    module = ast.fix_missing_locations(ast.Module(body=[contract_class], type_ignores=[]))
    exec(compile(module, str(source), "exec"), namespace)
    navigation = namespace["NativeNavigation"]()
    definitions = json.loads((root / "assets/config/screens.json").read_text(encoding="utf-8"))
    navigation.screen_map = {row["id"]: row for row in definitions}
    navigation.current_screen = initial_screen
    navigation.get_current_screen = Mock(return_value=True)
    navigation.ensure_current_screen_is_clean = Mock()
    navigation.logger = Mock()
    navigation._switch_screen = Mock()
    return navigation


@pytest.mark.parametrize("initial_screen", ["main", "click_enter", "menu"])
def test_startup_uses_native_navigation_ids_with_real_screen_graph(initial_screen):
    navigation = load_native_navigation(initial_screen)
    game, controller, _, log = load_startup()
    game["screen"] = navigation
    game["start"]()
    assert navigation.current_screen == "main"
    controller.stop_game.assert_not_called()
    assert log.hr.call_args_list[-1].args == ("完成", 2)
    if initial_screen != "main":
        assert navigation._switch_screen.call_count > 0


def test_native_navigation_rejects_the_registered_display_name_as_target_id():
    navigation = load_native_navigation("menu")
    display_name = navigation.screen_map["main"]["name"]
    assert display_name not in navigation.screen_map
    with pytest.raises(KeyError):
        navigation.change_to(display_name)
    assert navigation.current_screen == "menu"
    navigation._switch_screen.assert_not_called()
