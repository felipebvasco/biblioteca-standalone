import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def _clear_cache():
    """Throttle counters live in the cache; start every test from zero."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def _offline_holidays(monkeypatch):
    """National holidays come from the computed list in tests, never from BrasilAPI."""
    monkeypatch.setattr("apps.libraries.schedule.fetch_holidays", lambda year: None)
