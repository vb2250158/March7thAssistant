from unittest.mock import Mock

import pytest

from tasks import activity


@pytest.mark.parametrize("name", ["异器盈界", "位面分裂"])
def test_double_activity_uses_one_specific_entry_per_scan(monkeypatch, name):
    dispatched = []

    def start(task):
        dispatched.append(task.name)
        return True

    monkeypatch.setattr(activity.DoubleActivity, "start", start)
    monkeypatch.setattr(activity.CheckInActivity, "start", start)
    manager = activity.ActivityManager()
    full_name = name + "300%"
    manager._get_activity_names = Mock(side_effect=[
        [name, "巡星之礼", full_name, "巡光之礼", full_name],
        [full_name],
        [name],
    ])

    assert manager.check_and_run_activities() is True
    assert dispatched == [full_name, "巡星之礼", "巡光之礼"]
    dispatched.clear()
    assert manager.check_and_run_activities() is True
    assert dispatched == [full_name]
    dispatched.clear()
    assert manager.check_and_run_activities() is True
    assert dispatched == [name]


def test_different_double_activities_still_run_in_order(monkeypatch):
    dispatched = []

    def start(task):
        dispatched.append(task.name)
        return True

    monkeypatch.setattr(activity.DoubleActivity, "start", start)
    manager = activity.ActivityManager()
    manager._get_activity_names = Mock(return_value=["位面分裂300%", "异器盈界300%", "位面分裂"])

    assert manager.check_and_run_activities() is True
    assert dispatched == ["位面分裂300%", "异器盈界300%"]
