import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace

from PIL import Image
import pytest

from utils.recognition_input_export import export_recognition_input


def load_status(monkeypatch, automation, screen):
    monkeypatch.setitem(sys.modules, 'module.automation', SimpleNamespace(auto=automation))
    monkeypatch.setitem(sys.modules, 'module.screen', SimpleNamespace(screen=screen))
    monkeypatch.setitem(sys.modules, 'module.logger', SimpleNamespace(log=SimpleNamespace(
        hr=lambda *args: None, info=lambda *args: None)))
    path = Path(__file__).parents[1] / 'tasks/reward/quest_status.py'
    spec = importlib.util.spec_from_file_location('quest_status_under_test', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_status_inspection_uses_only_existing_navigation_and_native_inputs(monkeypatch, tmp_path):
    monkeypatch.setenv('MARCH7TH_INSPECTION_OUTPUT', str(tmp_path))
    calls = []
    class Automation:
        screenshot = Image.new('RGB', (1920, 1080), 'green')
        def find_element(self, target, method, threshold, **kwargs):
            calls.append(('recognize', target, method, threshold, kwargs))
            return ((10, 20), (30, 40))
        def __getattr__(self, name):
            raise AssertionError(f'Unexpected input or reward method: {name}')
    screen = SimpleNamespace(
        screen_map={'main': {'image_path': 'main.png'}, 'guide2': {'image_path': 'guide2.png'}},
        change_to=lambda name: calls.append(('navigate', name)))
    status = load_status(monkeypatch, Automation(), screen)
    assert status.inspect_daily_reward_status() is True
    assert [call for call in calls if call[0] == 'navigate'] == [
        ('navigate', 'main'), ('navigate', 'guide2'), ('navigate', 'main')]
    metadata = [json.loads(path.read_text(encoding='utf-8')) for path in tmp_path.glob('*.json')]
    assert {item['node'] for item in metadata} == {'account-before', 'daily-status', 'account-after'}
    for item in metadata:
        image = tmp_path / item['inputImage']
        assert hashlib.sha256(image.read_bytes()).hexdigest() == item['inputImageSha256']
        assert Image.open(image).size == (1920, 1080)
        assert item['frameCapturedAt'] is None and item['diagnosticOnly'] is True
    assert len(metadata) == 3


def test_missing_native_page_has_no_success_terminal(monkeypatch):
    automation = SimpleNamespace(find_element=lambda *args, **kwargs: None)
    screen = SimpleNamespace(screen_map={'main': {'image_path': 'main.png'}}, change_to=lambda name: None)
    status = load_status(monkeypatch, automation, screen)
    with pytest.raises(RuntimeError, match='main'):
        status.inspect_daily_reward_status()


def test_export_is_opt_in_and_export_failure_preserves_recognition(monkeypatch, tmp_path):
    class NoInput:
        def __getattr__(self, name):
            raise AssertionError(f'Exporter must not call {name}')
    monkeypatch.delenv('MARCH7TH_INSPECTION_OUTPUT', raising=False)
    export_recognition_input(NoInput(), 'daily-status', 'guide2.png', ((1, 2), (3, 4)))
    output_file = tmp_path / 'not-a-directory'
    output_file.write_text('preserve', encoding='utf-8')
    monkeypatch.setenv('MARCH7TH_INSPECTION_OUTPUT', str(output_file))
    original_result = ((1, 2), (3, 4))
    automation = SimpleNamespace(screenshot=Image.new('RGB', (20, 10)))
    export_recognition_input(automation, 'daily-status', 'guide2.png', original_result)
    assert original_result == ((1, 2), (3, 4))
    assert output_file.read_text(encoding='utf-8') == 'preserve'
