"""Real EXP digits and level badges, cut out exactly as the server cuts them, through the server's readers.

The only footage in Git: 40 small crops of digits, with no names, faces or chat. They test reading, not finding
the status bar, which needs whole frames (test_recorded_streams.py, test_live_capture_regressions.py).
"""
import json
import os
from pathlib import Path

from PIL import Image
import pytest

from exp_tracker.ocr.exp_grammar import interpret_exp
from exp_tracker.ocr.hud_locator import level_reading
from exp_tracker.ocr.recognition import configure_tesseract

ROOT = Path(__file__).resolve().parents[1]
CROPS = ROOT / 'tests/data/digit-crops'
OCR = ROOT / 'private/rapidocr/.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
LABELS = json.loads((CROPS / 'labels.json').read_text(encoding='utf-8'))


def crop(item):
    with Image.open(CROPS / item['file']) as image:return image.convert('RGB')


@pytest.fixture(scope='module')
def reader():
    if not OCR.is_file():pytest.skip('OCR environment absent (msxp install)')
    from exp_tracker.runtime.capture import ResidentNeural, neural_line
    resident = ResidentNeural()
    yield lambda image: neural_line(image, OCR, 30, resident=resident)['text']
    resident.close()


@pytest.mark.parametrize('item', [i for i in LABELS if 'percentage' in i], ids=lambda i: i['file'])
def test_real_exp_digits_are_read_correctly(reader, item):
    parsed = interpret_exp(reader(crop(item)))
    kind, strict = ('percentage', 'strict_percentage_only') if item['exp'] is None else ('full_exp', 'strict_full')
    reading = parsed[strict] or parsed[kind]['proposals'][0]['reading']
    assert float(reading['percentage']) == item['percentage']
    if item['exp'] is not None:assert int(reading['exp']) == item['exp']


@pytest.mark.parametrize('item', [i for i in LABELS if 'level' in i], ids=lambda i: i['file'])
def test_real_level_badges_are_read_correctly(item):
    configure_tesseract()  # Used only when the badge digit model is unsure.
    assert level_reading(crop(item))[0] == item['level']
