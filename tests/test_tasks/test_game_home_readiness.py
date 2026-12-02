"""Exercise the native PC startup predicate with the game's controller and input replaced."""
import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from tests.test_tasks.test_game_login_switch import startup


@pytest.fixture
def ready_game(startup, monkeypatch):
    game, controller = startup
    controller.switch_to_game.return_value = True
    controller.is_game_running.return_value = True
    game.screen.current_screen = "menu"
    game.auto.take_screenshot = Mock()
    game.auto.ocr_result = []
    monkeypatch.setattr(game, "game_login_switch", lambda config: None)
    monkeypatch.setattr(game, "task_power_request", Mock())
    monkeypatch.setattr(game, "verify_ready", Mock())
    monkeypatch.setattr(game, "log", Mock())
    monkeypatch.setattr(game, "pause_ctl", Mock())
    def wait(predicate, timeout, *args):
        return (any(predicate() for _ in range(2))
                if predicate.__name__ == "task_screen_ready" else True)
    monkeypatch.setattr(game, "wait_until", wait)
    return game, controller


def test_recognized_page_is_navigated_home_before_success(ready_game):
    game, controller = ready_game
    game.start()
    game.screen.change_to.assert_called_once_with("main")
    controller.stop_game.assert_not_called()
    assert game.log.hr.call_args_list[-1].args == ("完成", 2)


def test_unreachable_home_and_unknown_frames_cannot_report_success(ready_game):
    game, controller = ready_game
    game.screen.change_to.side_effect = RuntimeError("home unreachable")
    with pytest.raises(RuntimeError):
        game.start()
    assert 1 <= game.screen.change_to.call_count <= 3
    assert not any(call.args == ("完成", 2) for call in game.log.hr.call_args_list)


def test_recognition_timeout_stops_before_completion(ready_game):
    game, controller = ready_game
    game.screen.get_current_screen.return_value = False
    with pytest.raises(RuntimeError):
        game.start()
    game.screen.change_to.assert_not_called()
    assert not any(call.args == ("完成", 2) for call in game.log.hr.call_args_list)


def test_transient_unknown_frame_recovers_without_restarting(ready_game):
    game, controller = ready_game
    game.screen.get_current_screen.side_effect = [False, True]
    game.start()
    game.screen.change_to.assert_called_once_with("main")
    controller.stop_game.assert_not_called()


def test_handoff_exception_preserves_client(ready_game):
    game, controller = ready_game
    game.screen.get_current_screen.side_effect = game.InputInterrupted("operator")
    with pytest.raises(game.InputInterrupted):
        game.start()
    controller.stop_game.assert_not_called()


def test_task_specific_readiness_preserves_its_existing_page(ready_game):
    game, controller = ready_game
    game.start_game(screen_ready=lambda: "currencywars")
    game.screen.change_to.assert_not_called()
    controller.stop_game.assert_not_called()


@pytest.mark.parametrize("initial", ["main", "menu", "click_enter"])
def test_registered_graph_is_used_for_home(ready_game, monkeypatch, initial):
    from module.screen.screen import Screen
    game, controller = ready_game
    navigation = object.__new__(Screen)
    definitions = json.loads((Path(__file__).resolve().parents[2] / "assets/config/screens.json").read_text("utf8"))
    navigation.screen_map = {row["id"]: row for row in definitions}
    navigation.current_screen = initial
    navigation.get_current_screen = Mock(return_value=True)
    navigation.ensure_current_screen_is_clean = Mock()
    navigation._switch_screen = Mock()
    navigation.logger = Mock()
    monkeypatch.setattr(game, "screen", navigation)
    game.start()
    assert navigation.current_screen == "main"
    if initial != "main":
        assert navigation._switch_screen.called
    display_name = navigation.screen_map["main"]["name"]
    assert display_name not in navigation.screen_map
    with pytest.raises(KeyError):
        navigation.change_to(display_name)
