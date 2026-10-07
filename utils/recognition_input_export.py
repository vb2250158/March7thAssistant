"""Optional, passive export of an already-used recognition input."""

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import uuid


def export_recognition_input(automation, node, target, result):
    directory = os.environ.get('MARCH7TH_INSPECTION_OUTPUT')
    if not directory:
        return
    try:
        # Read the exact retained input. No screenshot provider or input method
        # is called here; export errors do not change the recognition result.
        observed_at = datetime.now(timezone.utc).isoformat()
        image = automation.screenshot.copy()
        recognition_id = uuid.uuid4().hex
        root = Path(directory)
        root.mkdir(parents=True, exist_ok=True)
        image_path = root / f'march7th-recognition-{recognition_id}.png'
        image.save(image_path, format='PNG')
        metadata = {
            'schemaVersion': 1, 'recognitionId': recognition_id,
            'node': node, 'method': 'official-image-template', 'target': target,
            'threshold': 0.9, 'result': result, 'inputImage': image_path.name,
            'imageSize': list(image.size), 'coordinateSpace': 'recognition-input-pixels',
            'inputImageSha256': hashlib.sha256(image_path.read_bytes()).hexdigest(),
            'observedAt': observed_at, 'frameCapturedAt': None,
            'frameCaptureTimeKnown': False, 'diagnosticOnly': True,
        }
        image_path.with_suffix('.json').write_text(
            json.dumps(metadata, ensure_ascii=False, sort_keys=True), encoding='utf-8')
    except Exception as error:
        try:
            automation.logger.warning(f'识别输入导出失败：{type(error).__name__}')
        except Exception:
            pass
