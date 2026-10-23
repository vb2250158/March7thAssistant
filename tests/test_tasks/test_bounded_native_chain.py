"""Full real Power -> Instance -> start/wait chain; only physical IO is inert."""
import ast
from pathlib import Path
import re
from types import SimpleNamespace
import unittest


def chain(*, power=80, initial=1, outcome='success', misread=None, click_delta=1, per_run=12, forbid_dismantle=True):
    state = dict(power=power, selected=initial, starts=[], decomposition=0, clock=0, clicks=0)
    cfg = SimpleNamespace(power_plan=[['拟造花萼（金）', '回忆之蕾', 3]], power_plan_keep=False,
        use_fuel=False, use_reserved_trailblaze_power=False, merge_immersifier=False,
        instance_names_challenge_count={'拟造花萼（金）': per_run}, instance_team_enable=False,
        tp_before_instance=False, auto_battle_detect_enable=False,
        notify_template={'InstanceNotCompleted': '{error}', 'RelicBagFull': 'full'})
    cfg.get_value = lambda key, default=None: getattr(cfg, key, default)
    cfg.set_value = lambda key, value: setattr(cfg, key, value)
    class Auto:
        matched_text = '传送'
        def get_single_line_text(self, *, crop, **kwargs):
            if crop[0] == 1588 / 1920:
                return str(state['power']) + '/300'
            return misread if misread is not None else '挑战次数' + str(state['selected'])
        def find_element(self, target, *args, **kwargs):
            if target.endswith('/guide/plus.png'): return (10, 20)
            if target.endswith('/fight/fight_again.png'): return outcome == 'success'
            if target.endswith('/fight/fight_fail.png'): return outcome == 'failure'
            if target == '背包内遗器持有数量已达上限': return outcome == 'bag-full'
            if target == '回忆之蕾': return True
            return False
        def click_element_with_pos(self, *args, **kwargs):
            state['selected'] += click_delta
            state['clicks'] += 1
        def click_element(self, target, *args, **kwargs):
            if isinstance(target, tuple): state['selected'] = initial
            if target == '开始挑战' or str(target).endswith('/fight/fight_again.png'):
                state['starts'].append(state['selected'])
                state['power'] -= state['selected'] * 10
            return True
        def press_key(self, *args, **kwargs): pass
        def mouse_scroll(self, *args, **kwargs): pass
    def now():
        state['clock'] += 1000 if state['starts'] and outcome == 'timeout' else 1
        return state['clock']
    def decompose():
        state['decomposition'] += 1
        return True
    def policy():
        if forbid_dismantle: raise PermissionError('controller forbids dismantle')
    def forbidden(*args, **kwargs): raise AssertionError('forbidden business branch')
    env = dict(cfg=cfg, auto=Auto(), re=re,
        log=SimpleNamespace(**{key: lambda *a, **k: None for key in ('hr', 'info', 'warning', 'error')}),
        time=SimpleNamespace(sleep=lambda _: None, monotonic=now),
        screen=SimpleNamespace(change_to=lambda *a: None, wait_for_screen_change=lambda *a: None),
        Character=SimpleNamespace(borrow=lambda: None), Relicset=SimpleNamespace(run=decompose, assert_dismantle_policy=policy),
        Base=SimpleNamespace(send_notification_with_screenshot=lambda *a: None),
        NotificationLevel=SimpleNamespace(ERROR='error'), Team=SimpleNamespace(change_to=forbidden),
        BuildTarget=SimpleNamespace(get_target_instance=forbidden),
        WeeklyRelicCleanup=SimpleNamespace(run=forbidden), Date=SimpleNamespace(is_weekly_day_due=forbidden))
    root = Path(__file__).parents[2]
    for name in ('Instance', 'Power'):
        path = root / 'tasks/power' / (name.lower() + '.py')
        node = next(n for n in ast.parse(path.read_text(encoding='utf-8')).body
                    if isinstance(n, ast.ClassDef) and n.name == name)
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), env)
    return env['Power'], state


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
        for outcome in ('failure', 'timeout'):
            power, state = chain(outcome=outcome)
            with self.assertRaises(RuntimeError): power.run_plan_only()
            self.assertEqual([3], state['starts'])

    def test_ordinary_power_bag_full_cannot_decompose_or_retry(self):
        power, state = chain(outcome='bag-full')
        with self.assertRaises(PermissionError):
            power.process('拟造花萼（金）', '回忆之蕾', planned_attempts=3)
        self.assertEqual([3], state['starts'])
        self.assertEqual(0, state['decomposition'])

    def test_insufficient_resource_does_not_partially_spend(self):
        for available in (0, 5, 10, 20, 29):
            power, state = chain(power=available)
            with self.assertRaises(RuntimeError): power.run_plan_only()
            self.assertEqual([], state['starts'])
            self.assertEqual(available, state['power'])


if __name__ == '__main__': unittest.main()
