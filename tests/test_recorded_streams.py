"""The server's capture path (layout-first HUD search, Tesseract, RapidOCR) on labelled frames of real recordings.

Frames come from the private golden set samples/twitch/labelled-frames/ (~300 MB, lossless; tools/extract_test_frames.py), or are
decoded from the recordings themselves when that set is absent. Neither is ever in Git. Labels and expected
outcomes are in data/recorded_frames.json.
It never accepts a wrong EXP pair (one known 9-as-8 misread must be contradicted by the EXP table), and frames
read correctly on 2026-10-23 must still read correctly; a rejected frame that now reads correctly is an
improvement, not a failure. Every 5th frame runs by default; MSXP_ALL_FRAMES=1 runs all 206.
"""
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess

from PIL import Image
import pytest

from exp_tracker.evidence.diagnostic_evidence import consistency
from tests.test_live_capture_regressions import readers, server_read  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((Path(__file__).parent / 'data/recorded_frames.json').read_text(encoding='utf-8'))
pytestmark = [pytest.mark.samples, pytest.mark.ocr]


def frames():
    chosen = [f for i, f in enumerate(DATA['frames']) if os.environ.get('MSXP_ALL_FRAMES') or i % 5 == 0 or f['expect'] == 'misread']
    return [pytest.param(f, id=f"{Path(f['video']).stem}-{f['seconds']}s") for f in chosen]


def frame_at(item):
    """The labelled frame as PNG: from the golden set if present, else decoded from its recording; None if neither exists."""
    saved = ROOT / 'samples/twitch/labelled-frames' / f"{Path(item['video']).stem}-{item['seconds']}s.webp"
    video = ROOT / item['video']
    if saved.is_file():
        with Image.open(saved) as image:buffer = BytesIO();image.convert('RGB').save(buffer, 'PNG', compress_level=1);return buffer.getvalue()
    elif shutil.which('ffmpeg') and video.is_file() and video.stat().st_size == DATA['videos'][item['video']]:
        return subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-ss', str(item['seconds']), '-i', str(video), '-frames:v',
                               '1', '-f', 'image2pipe', '-c:v', 'png', 'pipe:1'], check=True, capture_output=True, timeout=120).stdout


@pytest.mark.parametrize('item', frames())
def test_live_reader_never_accepts_a_wrong_pair_and_keeps_its_coverage(readers, item):
    png = frame_at(item)
    if png is None:pytest.skip('Private golden frames and recording absent (tools/extract_test_frames.py)')
    result = server_read(readers, png)
    got, label = result.get('candidate'), [item['exp'], item['percentage']]
    if item['expect'] == 'misread' and got not in (None, label):
        # A 9 read as an 8 in a tiny HUD font: 1,241 / 1,242 is 99.92%, so the tracker must reject the pair.
        assert consistency(dict(exp=str(got[0]), percentage=f'{got[1]:.2f}'), result['visual_level'])['status'] == 'invalid'
        return
    assert got is None or got == label, f'accepted a wrong EXP pair {got}; label {label}'
    if item['expect'] == 'read':
        assert got == label, f"no longer read ({result['status']}: {result['reasons']}); label {label}"
