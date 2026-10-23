"""Opt-in daily reward status inspection; never invoke reward collection."""

from module.automation import auto
from module.logger import log
from module.screen import screen
from utils.recognition_input_export import export_recognition_input


def _inspect_screen(screen_id, node):
    screen.change_to(screen_id)
    target = screen.screen_map[screen_id]['image_path']
    result = auto.find_element(target, 'image', 0.9, max_retries=10, relative=True)
    export_recognition_input(auto, node, target, result)
    if not result:
        raise RuntimeError(f'每日实训状态查看未确认页面：{screen_id}')


def inspect_daily_reward_status():
    """Read three native recognition inputs using the existing screen graph.

    Success means that the status page was readable. It does not assert that
    rewards were claimed. Consumers must independently inspect the saved input.
    Normal daily and reward commands never call this function.
    """
    log.hr('每日实训奖励状态查看', 0)
    _inspect_screen('main', 'account-before')
    _inspect_screen('guide2', 'daily-status')
    _inspect_screen('main', 'account-after')
    log.info('daily_status_inspection_terminal: readable; no reward collection executed')
    log.hr('每日实训奖励状态查看完成', 2)
    return True


def inspect_goal_status():
    """Read both official task pages and natural power; no claim or refill."""
    from tasks.daily.tasks import Tasks
    _inspect_screen('main', 'account-before')
    _inspect_screen('guide2', 'daily-status')
    Tasks('./assets/config/task_mappings.json').scroll()
    _inspect_screen('guide2', 'daily-status-end')
    _inspect_screen('map', 'power-status')
    _inspect_screen('main', 'account-after')
    log.info('daily_status_inspection_terminal: readable; no reward collection executed')
    return True


def run_goal_only():
    """No task solving: claim only when official inspection already proves goal.

    The scorer is limited to the original supported task names/official point
    values. An incomplete or changed task set cannot invoke another activity.
    """
    from tasks.daily.tasks import Tasks
    screen.change_to('guide2')
    tasks = Tasks('./assets/config/task_mappings.json')
    tasks.start()
    scores = {'登录游戏': 100, '派遣委托或收取1次委托奖励': 100,
        '累计消耗120点开拓力': 200, '使用支援角色并获得战斗胜利1次': 200,
        '完成1次「拟造花萼（金）」': 100, '使用1次「万能合成机」': 100,
        '完成1次「差分宇宙」或「货币战争」': 500}
    if not tasks.daily_tasks or any(key not in scores for key in tasks.daily_tasks):
        raise RuntimeError('当前官方任务条件不在冻结范围；仅观察后停止')
    score = sum(scores[key] for key, pending in tasks.daily_tasks.items() if pending is False)
    log.info(f'当前累计分数：{score}/500')
    if score < 500:
        raise RuntimeError('实训目标仍不足500；禁止追加任务或资源')
    from tasks.reward.quest import Quest
    Quest('实训已完成项领取', True, 'guide2').start()
    # Same-invocation fresh native pixels remain necessary for reward acceptance.
    return inspect_daily_reward_status()
