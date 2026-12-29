"""Pytest configuration for Water Network Tools."""

from pathlib import Path
import sys

import pytest


PLUGIN_PARENT = Path(__file__).resolve().parents[1]

for directory in (PLUGIN_PARENT, PLUGIN_PARENT / "packaging"):
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))


def pytest_configure(config):
    """Register the marker used by tests that need a QGIS runtime."""
    config.addinivalue_line("markers", "qgis: tests that require a working QGIS Python environment")


@pytest.fixture(autouse=True)
def qgis_tests_use_english_locale(monkeypatch):
    """Keep tests independent from the user's persisted QGIS UI language."""
    try:
        from qgis.PyQt.QtCore import QSettings
    except ImportError:
        yield
        return

    monkeypatch.setenv('WNT_LOCALE', 'en')
    settings = QSettings()
    previous_locale = settings.value('locale/userLocale', '')
    settings.setValue('locale/userLocale', 'en')

    try:
        yield
    finally:
        settings.setValue('locale/userLocale', previous_locale)
