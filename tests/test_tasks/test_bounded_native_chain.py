"""Replay the native PC power readout, selector, start, HUD and settlement without a game window."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from PIL import Image
import pytest


def chain(*, power=80, initial=1, outcome="success", misread=None, click_delta=1, per_run=12, forbid_dismantle=True):
    from tasks.power import power as owner, instance, readout

    state = dict(power=power, selected=initial, starts=[], decomposition=0, clock=0, clicks=0)
    cfg = SimpleNamespace(power_plan=[["拟造花萼（金）", "回忆之蕾", 3]], power_plan_keep=False,
        use_fuel=False, use_reserved_trailblaze_power=False, merge_immersifier=False,
        instance_names_challenge_count={"拟造花萼（金）": per_run}, instance_team_enable=False,
        borrow_enable=False, auto_battle_detect_enable=False, relic_bag_cleanup_enable=True)
    cfg.get_value = lambda key, default=None: getattr(cfg, key, default)
    cfg.set_value = lambda key, value: setattr(cfg, key, value)

    def sleep(seconds):
        state["clock"] += seconds

    def find(target, *args, **kwargs):
        if isinstance(target, tuple):
            if "背包内遗器持有数量已达上限" in target and outcome in ("bag-full", "disconnect"):
                auto.matched_text = "背包内遗器持有数量已达上限" if outcome == "bag-full" else "连接中断"
                return True
            return "尝试重连" in target and outcome == "disconnect"
        if target.endswith("/guide/plus.png") or target == "开始挑战":
            return target
        if target == instance.PAUSE:
            state["saw_hud"] = True
            return outcome not in ("timeout", "stale")
        if target == instance.FIGHT_AGAIN:
            return outcome == "stale" or (outcome == "success" and state.get("saw_hud", False))
        return target == instance.FIGHT_FAIL and outcome == "failure"

    def click(target, *_args, **_kwargs):
        if target == "开始挑战":
            state["starts"].append(state["selected"])
            state["power"] -= 10 * state["selected"]
        elif str(target).endswith("/guide/plus.png"):
            state["selected"] += click_delta
            state["clicks"] += 1
        return True

    auto = SimpleNamespace(find_element=find, click_element=click, click_element_with_pos=click,
        get_single_line_text=lambda **kwargs: misread if misread is not None else "挑战次数"+str(state["selected"]),
        take_screenshot=lambda **kwargs: (Image.new("RGB", (128, 40)), None, None))
    frame_ocr = SimpleNamespace(recognize_multi_lines=lambda frame: [([[0, 0]], (str(state["power"])+"/300", .99))])

    def run():
        with pytest.MonkeyPatch.context() as m:
            for mod in (owner, instance):
                m.setattr(mod, "auto", auto)
                m.setattr(mod, "cfg", cfg)
                m.setattr(mod, "screen", Mock())
            m.setattr(instance, "time", SimpleNamespace(sleep=sleep, monotonic=lambda: state["clock"]))
            m.setattr(instance, "ENTRY_TIMEOUT", 2)
            m.setattr(instance, "BATTLE_TIMEOUT", 2)
            m.setattr(instance, "battle_speed_visible", lambda _: False)
            m.setattr(instance, "game_option_enabled", lambda *args: False)
            m.setattr(readout, "ocr", frame_ocr)
            m.setattr(owner, "save_reading", Mock())
            m.setattr(owner, "supplement", Mock(side_effect=AssertionError("supplement called")))
            m.setattr(owner.Instance, "prepare_instance", lambda *args: True)
            m.setattr(owner.Instance, "heal_teams", Mock())
            m.setattr(owner.Instance, "select_world_team", Mock())
            m.setattr(instance.Relicset, "run", Mock(side_effect=AssertionError("dismantle called")))
            if forbid_dismantle:
                m.setenv("MARCH7TH_FORBID_DISMANTLE", "1")
            return owner.Power.run_plan_only()
    return SimpleNamespace(run_plan_only=run), state


class NativeBoundTests(unittest.TestCase):
    def test_physical_count_and_spend_stay_three(self):
        for available in (30, 40, 80, 300):
            for initial in (1, 2, 3):
                for per_run in (1, 2, 12, 24):
                    with self.subTest(available=available, initial=initial, per_run=per_run):
                        power, state = chain(power=available, initial=initial, per_run=per_run)
                        self.assertTrue(power.run_plan_only())
                        self.assertEqual([3], state['starts'])
                        self.assertEqual(available - 30, state['power'])

    def test_larger_initial_ui_count_stops_before_any_increment_or_challenge(self):
        for initial in (4, 6, 12, 24):
            power, state = chain(initial=initial)
            with self.assertRaises(RuntimeError): power.run_plan_only()
            self.assertEqual([], state['starts'])
            self.assertEqual(0, state['clicks'])
            self.assertEqual(80, state['power'])

    def test_bad_or_ambiguous_count_never_starts(self):
        for text in ('3', '挑战次数3/24', '挑战次数3 30', '挑战次数O', '', '挑战次数25'):
            power, state = chain(misread=text)
            with self.assertRaises(RuntimeError): power.run_plan_only()
            self.assertEqual([], state['starts'])

    def test_lost_double_or_unapplied_click_stops(self):
        for delta in (0, 2, 3):
            power, state = chain(click_delta=delta)
            with self.assertRaises(RuntimeError): power.run_plan_only()
            self.assertEqual([], state['starts'])

    def test_bag_full_cannot_decompose_or_restart(self):
        power, state = chain(outcome='bag-full')
        with self.assertRaises(RuntimeError): power.run_plan_only()
        self.assertEqual(0, state['decomposition'])
        self.assertEqual([3], state['starts'])

    def test_unknown_result_keeps_single_invocation(self):
        for outcome in ('failure', 'timeout', 'stale', 'disconnect'):
            power, state = chain(outcome=outcome)
            with self.assertRaises(RuntimeError): power.run_plan_only()
            self.assertEqual([3], state['starts'])

    def test_ordinary_power_bag_full_rejects_before_confirmation(self):
        from tasks.power import instance
        with pytest.MonkeyPatch.context() as changes:
            changes.setenv("MARCH7TH_FORBID_DISMANTLE", "1")
            display = Mock()
            changes.setattr(instance, "auto", display)
            with self.assertRaises(PermissionError):
                instance.Instance.clean_full_bag()
            self.assertEqual(display.mock_calls, [])

    def test_insufficient_resource_does_not_partially_spend(self):
        for available in (0, 5, 10, 20, 29):
            power, state = chain(power=available)
            with self.assertRaises(RuntimeError): power.run_plan_only()
            self.assertEqual([], state['starts'])
            self.assertEqual(available, state['power'])


if __name__ == '__main__': unittest.main()
