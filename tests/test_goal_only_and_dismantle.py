import ast
from pathlib import Path
from types import SimpleNamespace
import sys

import pytest

ROOT = Path(__file__).parents[1]


def load_class(name, relative, env):
    path = ROOT/relative
    node = next(n for n in ast.parse(path.read_text(encoding='utf-8')).body if isinstance(n,ast.ClassDef) and n.name==name)
    exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec'),env)
    return env[name]


def test_all_dismantle_entries_stop_before_any_ui():
    def forbidden(*a,**kw): raise AssertionError('UI reached before policy')
    env={'os':SimpleNamespace(environ={'MARCH7TH_FORBID_DISMANTLE':'1'}),
         'log':SimpleNamespace(hr=forbidden),'auto':SimpleNamespace(click_element=forbidden),
         '_crop':lambda *args:args}
    relic=load_class('Relicset','tasks/power/relicset.py',env)
    weekly=load_class('WeeklyRelicCleanup','tasks/power/weekly_relic_cleanup.py',env)
    for call in (relic.run,relic.start_break_down_relicset,weekly.run):
        with pytest.raises(PermissionError):call()


@pytest.mark.parametrize('tasks,claim',[
    ({},False),({'unknown condition':False},False),({'累计消耗120点开拓力':True,'登录游戏':False},False),
    ({'累计消耗120点开拓力':False,'登录游戏':False,'派遣委托或收取1次委托奖励':False,
      '完成1次「拟造花萼（金）」':False,'使用1次「万能合成机」':False},True),
])
def test_goal_only_never_solves_another_task(monkeypatch,tasks,claim):
    calls=[]
    class Tasks:
        def __init__(self,*a):self.daily_tasks=tasks
        def start(self):calls.append('inspect')
    class Quest:
        def __init__(self,*a):pass
        def start(self):calls.append('claim-known')
    monkeypatch.setitem(sys.modules,'tasks.daily.tasks',SimpleNamespace(Tasks=Tasks))
    monkeypatch.setitem(sys.modules,'tasks.reward.quest',SimpleNamespace(Quest=Quest))
    path=ROOT/'tasks/reward/quest_status.py'
    node=next(n for n in ast.parse(path.read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef) and n.name=='run_goal_only')
    env={'screen':SimpleNamespace(change_to=lambda _:None),'log':SimpleNamespace(info=lambda _:None),
         'inspect_daily_reward_status':lambda:calls.append('fresh-status') or True}
    exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec'),env)
    if claim:
        assert env['run_goal_only']() is True
        assert calls==['inspect','claim-known','fresh-status']
    else:
        with pytest.raises(RuntimeError):env['run_goal_only']()
        assert calls==['inspect']
