"""Shared pytest setup."""
import subprocess
import os
from pathlib import Path
import sqlite3
import sys

import pytest

from exp_tracker.msxp import tesseract


# Windows cannot fork, so these would only ever show as skips there.
collect_ignore = [] if sys.platform == 'linux' else ['test_preloaded_streamlink_linux.py']
_connect = sqlite3.connect


def _connect_without_disk_waits(*args, **kwargs):
    """Test databases are thrown away, so nothing needs to survive a power cut."""
    database = _connect(*args, **kwargs)
    database.execute('PRAGMA synchronous=OFF').close()
    return database


sqlite3.connect = _connect_without_disk_waits


SLOW = 'msxp/slow-tests'  # In .pytest_cache: tests that took 1 s or more the last time they ran.


def pytest_addoption(parser):
    parser.addoption('--quick', action='store_true', help='leave out the tests that took 1 s or more the last time they ran')


def slow_tests(config):
    return set(config.cache.get(SLOW, [])) if hasattr(config, 'cache') else set()


def pytest_collection_modifyitems(config, items):
    if config.getoption('--quick'):
        slow = slow_tests(config)
        items[:] = [item for item in items if item.nodeid not in slow]


class SaveSlowTests:
    def __init__(self, config):self.config, self.seconds = config, {}

    def pytest_runtest_logreport(self, report):
        self.seconds[report.nodeid] = self.seconds.get(report.nodeid, 0) + report.duration

    def pytest_sessionfinish(self):
        slow = slow_tests(self.config) - set(self.seconds) | {name for name, spent in self.seconds.items() if spent >= 1}
        if self.seconds and hasattr(self.config, 'cache'):self.config.cache.set(SLOW, sorted(slow))


def pytest_configure(config):
    if not hasattr(config, 'workerinput'):config.pluginmanager.register(SaveSlowTests(config))


def pytest_report_header(config):
    """The installed Tesseract differs between machines (5.4.0 on Windows, 5.5.3 from Homebrew) and reads some blurred
    crops differently: shown first, so a test that passes elsewhere and fails here is easy to place."""
    left_out = len(slow_tests(config))
    quick = [f'--quick: leaving out {left_out} slow tests; run the full suite before committing' if left_out else
             '--quick: no timings saved yet, so this run includes every test and saves them'] if config.getoption('--quick') else []
    executable = tesseract()
    if not executable:return [*quick, 'tesseract: not installed (OCR tests skip)']
    try:version = subprocess.run([executable, '--version'], capture_output=True, text=True, timeout=10).stdout.splitlines()[0]
    except (OSError, subprocess.SubprocessError, IndexError):version = 'version unreadable'
    return [*quick, f'tesseract (Python tracker): {version}; /local replays use the vendored tesseract.js-core 7.0.0']


@pytest.fixture(autouse=True)
def checkout_pythonpath(monkeypatch):
    """Subprocesses must exercise this checkout, including when a worktree borrows its venv."""
    source=str(Path(__file__).resolve().parents[1]/'src')
    monkeypatch.setenv('PYTHONPATH',source+os.pathsep+os.environ.get('PYTHONPATH',''))


@pytest.fixture(autouse=True)
def offline_roster_adds(monkeypatch):
    from exp_tracker.storage.streamer_roster import _twitch_users
    monkeypatch.setattr(_twitch_users, 'lookup', lambda *_: {})
