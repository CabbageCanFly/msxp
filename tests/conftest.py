"""Shared pytest setup."""
import subprocess
import os
from pathlib import Path

import pytest

from exp_tracker.msxp import tesseract


def pytest_report_header():
    """The installed Tesseract differs between machines (5.4.0 on Windows, 5.5.3 from Homebrew) and reads some blurred
    crops differently: shown first, so a test that passes elsewhere and fails here is easy to place."""
    executable = tesseract()
    if not executable:return 'tesseract: not installed (OCR tests skip)'
    try:version = subprocess.run([executable, '--version'], capture_output=True, text=True, timeout=10).stdout.splitlines()[0]
    except (OSError, subprocess.SubprocessError, IndexError):version = 'version unreadable'
    return f'tesseract (Python tracker): {version}; /local replays use the vendored tesseract.js-core 7.0.0'


@pytest.fixture(autouse=True)
def checkout_pythonpath(monkeypatch):
    """Subprocesses must exercise this checkout, including when a worktree borrows its venv."""
    source=str(Path(__file__).resolve().parents[1]/'src')
    monkeypatch.setenv('PYTHONPATH',source+os.pathsep+os.environ.get('PYTHONPATH',''))


@pytest.fixture(autouse=True)
def offline_roster_adds(monkeypatch):
    from exp_tracker.storage.streamer_roster import _twitch_users
    monkeypatch.setattr(_twitch_users, 'lookup', lambda *_: {})
