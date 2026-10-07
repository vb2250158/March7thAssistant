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
