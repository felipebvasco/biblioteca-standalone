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


@pytest.fixture(autouse=True)
def _the_library(request):
    """Every installation serves one library: database tests start with it created (as after
    the setup). Tests about an installation not set up yet delete it."""
    uses_db = request.node.get_closest_marker("django_db") or {"db", "transactional_db"} & set(
        request.fixturenames
    )
    if uses_db:
        request.getfixturevalue("db")
        from apps.libraries.tests.factories import make_library

        make_library()
