"""Official Power methods with inert dependencies, no controller or game import."""
import ast
import copy
from pathlib import Path
from types import SimpleNamespace
import unittest


class BoundedPlanTests(unittest.TestCase):
    def load(self, power=80, count=3, outcome=True, plan=None, **settings):
        path=Path(__file__).parents[2]/'tasks/power/power.py'
        cls=copy.deepcopy(next(n for n in ast.parse(path.read_text(encoding='utf-8')).body
                               if isinstance(n,ast.ClassDef) and n.name=='Power'))
        cfg=SimpleNamespace(power_plan=plan if plan is not None else [['拟造花萼（金）','回忆之蕾',count]],
            power_plan_keep=False, use_fuel=False, use_reserved_trailblaze_power=False, merge_immersifier=False,
            instance_type='拟造花萼（金）',instance_names={'拟造花萼（金）':'回忆之蕾'},
            instance_names_challenge_count={'拟造花萼（金）':12},build_target_enable=False)
        for key,value in settings.items():setattr(cfg,key,value)
        cfg.get_value=lambda key,default=None:getattr(cfg,key,default)
        cfg.set_value=lambda key,value:setattr(cfg,key,value)
        state={'power':power,'calls':[],'reads':0}
        from tasks.power.policy import INSTANCE_LIMITS, PowerError, SupportDemand
        from unittest.mock import Mock
        selected = []
        def select(count):
            selected.append(count)
            return True
        def start(*args, **kwargs):
            self.assertTrue(kwargs['bounded'])
            state['calls'].append((selected[-1], 1))
            state['power'] -= selected[-1] * 10
        log = Mock()
        instance = SimpleNamespace(prepare_instance=lambda *args: True,
            set_bounded_challenge_count=select, start_instance=start,
            wait_fight=lambda *, bounded: bounded and outcome, complete_run=lambda kind: None)
        env = dict(cfg=cfg, log=log, Instance=instance, INSTANCE_LIMITS=INSTANCE_LIMITS,
                   SupportDemand=SupportDemand, PowerError=PowerError, save_reading=Mock())
        exec(compile(ast.fix_missing_locations(ast.Module(body=[cls],type_ignores=[])),str(path),'exec'),env)
        klass = env['Power']
        def get(*, use_supplement):
            self.assertFalse(use_supplement)
            state['reads'] += 1
            return state['power']
        klass.get = staticmethod(get)
        klass.run_weekly_relic_cleanup = staticmethod(Mock(side_effect=AssertionError('cleanup called')))
        return klass,cfg,state

    def test_three_requests_do_not_clear_extra_power(self):
        for amount in (30,40,80,300):
            with self.subTest(amount=amount):
                power,cfg,state=self.load(power=amount)
                self.assertTrue(power.run_plan_only())
                self.assertEqual(state['calls'],[(3,1)])
                self.assertEqual(state['power'],amount-30)
                self.assertEqual(cfg.power_plan,[])

    def test_single_and_largest_supported_plan_are_bounded(self):
        for count in (1,2,3):
            with self.subTest(count=count):
                power,_,state=self.load(power=300,count=count)
                power.run_plan_only()
                self.assertEqual(sum(n*r for n,r in state['calls']),count)

    def test_unknown_result_does_not_retry_consumption(self):
        power,cfg,state=self.load(outcome=False)
        with self.assertRaisesRegex(RuntimeError,'结果未确认'):power.run_plan_only()
        self.assertEqual(state['calls'],[(3,1)])
        self.assertEqual(state['power'],50)
        self.assertEqual(cfg.power_plan[0][2],3)

    def test_zero_or_partial_available_power_is_not_success(self):
        for amount in (5,20):
            with self.subTest(amount=amount):
                power,_,state=self.load(power=amount)
                with self.assertRaisesRegex(RuntimeError,'未完成'):power.run_plan_only()
                self.assertLessEqual(sum(n*r for n,r in state['calls']),2)

    def test_refill_or_merge_is_rejected_before_read(self):
        for key in ('use_fuel','use_reserved_trailblaze_power','merge_immersifier'):
            for value in (True,'false',None):
                with self.subTest(key=key,value=value):
                    power,_,state=self.load(**{key:value})
                    with self.assertRaises(ValueError):power.run_plan_only()
                    self.assertEqual(state['reads'],0)
                    self.assertEqual(state['calls'],[])

    def test_bad_count_cannot_start(self):
        for count in (0,-1,4,12,24,25,True,3.0,'3'):
            with self.subTest(count=count):
                power,_,state=self.load(count=count)
                with self.assertRaises(ValueError):power.run_plan_only()
                self.assertEqual(state['reads'],0)

    def test_bad_plan_cannot_start(self):
        for plan in ([],[['拟造花萼（金）','回忆之蕾',3]]*2,[['侵蚀隧洞','睿治之径',1]],
                     [['拟造花萼（金）','无',3]],[['拟造花萼（金）','unknown',3]],[[]]):
            with self.subTest(plan=plan):
                power,_,state=self.load(plan=plan)
                with self.assertRaises(ValueError):power.run_plan_only()
                self.assertEqual(state['reads'],0)

    def test_keep_plan_is_not_a_resume_authorization(self):
        power,cfg,state=self.load(power_plan_keep=True)
        power.run_plan_only()
        self.assertEqual(cfg.power_plan,[['拟造花萼（金）','回忆之蕾',3]])
        self.assertEqual(state['calls'],[(3,1)])

    def test_ordinary_process_uses_the_upstream_batch_engine(self):
        power, _, _ = self.load()
        from unittest.mock import Mock
        power._run_instance = Mock(return_value=iter([2, 1]))
        self.assertEqual(power.process('拟造花萼（金）','回忆之蕾',planned_attempts=3),3)
        power._run_instance.assert_called_once_with('拟造花萼（金）','回忆之蕾',3,
                                                      support=None, immersifier_only=False)

    def test_cli_definition_and_dispatch_are_present(self):
        source=Path(__file__).parents[2]
        main=(source/'main.py').read_text(encoding='utf-8')
        tasks=(source/'utils/tasks.py').read_text(encoding='utf-8')
        self.assertIn('"power_plan": Power.run_plan_only',main)
        self.assertIn('"daily_status", "power", "power_plan",',main)
        self.assertIn('"power_plan": "仅执行有界体力计划"',tasks)


if __name__=='__main__':unittest.main()
