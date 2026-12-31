import sys
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock

import psutil
import pytest

from utils import memory_diagnostics as memory


@pytest.fixture(autouse=True)
def isolated_reports(monkeypatch):
    monkeypatch.setattr(memory, "_reports", memory._Reports())


def test_snapshot_survives_inaccessible_game(monkeypatch):
    gib = 1024**3
    monkeypatch.setattr(memory, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setenv("SystemDrive", "C:")
    monkeypatch.setattr(psutil, "virtual_memory", lambda: SimpleNamespace(available=gib // 4, total=16 * gib))
    monkeypatch.setattr(psutil, "Process", lambda: SimpleNamespace(memory_info=lambda: SimpleNamespace(rss=gib)))
    monkeypatch.setattr(psutil, "disk_usage", lambda disk: SimpleNamespace(free=3 * gib))
    monkeypatch.setattr(memory, "_windows_commit", lambda: (25 * gib, 26 * gib))
    monkeypatch.setattr(memory, "_game_rss", Mock(side_effect=PermissionError))
    snapshot = memory._snapshot()
    assert "0.25/16.00 GiB" in snapshot
    assert "助手当前进程 RSS=1.00 GiB" in snapshot
    assert "系统提交量/上限=25.00/26.00 GiB" in snapshot
    assert "系统盘剩余=3.00 GiB" in snapshot
    assert "游戏进程 RSS=不可用" in snapshot


@pytest.mark.skipif(sys.platform != "win32", reason="Windows 系统提交量")
def test_windows_commit():
    used, limit = memory._windows_commit()
    assert 0 < used <= limit


def test_non_windows_snapshot_skips_windows_queries(monkeypatch):
    monkeypatch.setattr(memory, "sys", SimpleNamespace(platform="linux"))
    query = Mock()
    monkeypatch.setattr(memory, "_windows_commit", query)
    assert "物理内存" in memory._snapshot()
    query.assert_not_called()


def test_low_memory_does_not_suppress_first_failure(monkeypatch):
    logger = Mock()
    snapshot = Mock(return_value="测试快照")
    monkeypatch.setattr(memory, "_snapshot", snapshot)
    clock = SimpleNamespace(monotonic=Mock(return_value=10))
    monkeypatch.setattr(memory, "time", clock)
    memory.report_memory(logger, "OCR", error=ValueError("bad shape"))
    snapshot.assert_not_called()
    for _ in range(2):
        memory.report_memory(logger, "OCR")
        memory.report_memory(logger, "OCR", error=RuntimeError("ONNXRuntimeError: bad allocation"))
        memory.report_memory(logger, "图片匹配", error=RuntimeError("(-4:Insufficient memory)"))
    assert snapshot.call_count == 2
    assert "分配失败" in logger.warning.call_args.args[0]
    clock.monotonic.return_value += 60
    memory.report_memory(logger, "图片匹配", error=MemoryError())
    assert snapshot.call_count == 3


def test_wrapped_memory_error_and_failed_diagnostics(monkeypatch):
    error = RuntimeError("OCR 初始化失败")
    error.__cause__ = MemoryError()
    snapshot = Mock(side_effect=MemoryError)
    monkeypatch.setattr(memory, "_snapshot", snapshot)
    memory.report_memory(Mock(), "OCR", error=error)
    snapshot.assert_called_once()


def test_worker_thread_failures_share_hint_and_throttle(monkeypatch):
    snapshot = Mock(return_value="测试快照")
    monkeypatch.setattr(memory, "_snapshot", snapshot)
    for _ in range(3):
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(memory.report_memory, Mock(), "OCR", error=MemoryError()).result()
    snapshot.assert_called_once()
    assert "OCR曾申请内存失败" in memory.game_exit_message()


def test_ordinary_error_keeps_text_and_adds_recent_failure_once(monkeypatch):
    clock = SimpleNamespace(monotonic=Mock(return_value=0))
    monkeypatch.setattr(memory, "time", clock)
    monkeypatch.setattr(memory, "_snapshot", Mock(return_value="测试快照"))
    error = RuntimeError("等待界面超时")
    assert memory.task_error_message(error, Mock()) == "等待界面超时"
    memory.report_memory(Mock(), "图片匹配", error=MemoryError())
    message = memory.task_error_message(error, Mock())
    assert message.startswith("等待界面超时") and "图片匹配曾申请内存失败" in message
    exited = memory.game_exit_message()
    assert memory.task_error_message(RuntimeError(exited), Mock()) == exited
    clock.monotonic.return_value = 31
    assert memory.task_error_message(error, Mock()) == "等待界面超时"


def test_exit_hint_uses_latest_failure_even_when_snapshot_throttled(monkeypatch):
    clock = SimpleNamespace(monotonic=Mock(return_value=0))
    monkeypatch.setattr(memory, "time", clock)
    monkeypatch.setattr(memory, "_snapshot", Mock(return_value="测试快照"))
    original = "游戏进程已退出，游戏窗口已关闭"
    memory.report_memory(Mock(), "OCR")
    memory.report_memory(Mock(), "图片匹配", error=ValueError("failed to allocate port"))
    assert memory.game_exit_message() == original
    memory.report_memory(Mock(), "OCR", error=RuntimeError("bad allocation"))
    clock.monotonic.return_value = 25
    memory.report_memory(Mock(), "图片匹配", error=RuntimeError("cv::OutOfMemoryError"))
    clock.monotonic.return_value = 37
    assert "图片匹配曾申请内存失败" in memory.game_exit_message()
    clock.monotonic.return_value = 56
    assert memory.game_exit_message() == original
    memory.report_memory(Mock(), "OCR", error=MemoryError())
    memory.reset_memory_context()
    assert memory.game_exit_message() == original


def test_allocation_cooldown_uses_last_failure_across_steps(monkeypatch):
    clock = SimpleNamespace(monotonic=Mock(return_value=0))
    monkeypatch.setattr(memory, "time", clock)
    snapshot = Mock(return_value="测试快照")
    monkeypatch.setattr(memory, "_snapshot", snapshot)
    memory.report_memory(Mock(), "OCR")
    memory.report_memory(Mock(), "图片匹配", error=ValueError("bad shape"))
    assert not memory.recent_allocation_failure()

    memory.report_memory(Mock(), "图片匹配", error=MemoryError())
    clock.monotonic.return_value = 8
    memory.report_memory(Mock(), "图片匹配", error=RuntimeError("cv::OutOfMemoryError"))
    assert snapshot.call_count == 2  # 低内存告警和首次失败各一次
    memory.reset_memory_context()
    assert "申请内存失败" not in memory.game_exit_message()
    clock.monotonic.return_value = 38
    assert memory.recent_allocation_failure()
    clock.monotonic.return_value = 38.1
    assert not memory.recent_allocation_failure()


def test_windows_commit_pressure_does_not_record_an_allocation_failure(monkeypatch):
    gib = 1024**3
    query = Mock(side_effect=[(25 * gib, 26 * gib), (25 * gib, 26 * gib + 1),
                              (gib, gib), OSError(), (0, 0), (gib + 1, gib)])
    monkeypatch.setattr(memory, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(memory, "_windows_commit", query)
    assert [memory.low_windows_commit() for _ in range(6)] == [True, False, True, False, False, False]
    assert not memory.recent_allocation_failure()
    monkeypatch.setattr(memory, "sys", SimpleNamespace(platform="linux"))
    assert not memory.low_windows_commit()
    assert query.call_count == 6
