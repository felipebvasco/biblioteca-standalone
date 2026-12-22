import pytest
from django.core.cache import cache


def _uses_db(request) -> bool:
    return bool(
        request.node.get_closest_marker("django_db")
        or {"db", "transactional_db"} & set(request.fixturenames)
    )


@pytest.fixture(autouse=True)
def _clear_cache(request):
    """Throttle counters live in the cache (a database table); start every test from zero.
    Tests without the database cannot reach it, and need not."""
    if not _uses_db(request):
        yield
        return
    request.getfixturevalue("db")
    cache.clear()  # what a test writes is rolled back with its transaction
    yield


@pytest.fixture(autouse=True)
def _offline_holidays(monkeypatch):
    """National holidays come from the computed list in tests, never from BrasilAPI."""
    monkeypatch.setattr("apps.libraries.schedule.fetch_holidays", lambda year: None)


@pytest.fixture(autouse=True)
def _the_library(request):
    """Every installation serves one library: database tests start with it created (as after
    the setup). Tests about an installation not set up yet delete it."""
    if _uses_db(request):
        request.getfixturevalue("db")
        from apps.libraries.tests.factories import make_library

        make_library()
