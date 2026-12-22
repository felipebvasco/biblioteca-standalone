"""Values computed once per request (e.g. the library's loan rules, read by every row of a
list). Outside a request (commands, the scheduler) nothing is kept: each call computes."""

from collections.abc import Callable
from contextvars import ContextVar

_store: ContextVar[dict | None] = ContextVar("request_cache", default=None)


def remember[T](key, compute: Callable[[], T]) -> T:
    store = _store.get()
    if store is None:
        return compute()
    if key not in store:
        store[key] = compute()
    return store[key]


def forget(key) -> None:
    store = _store.get()
    if store is not None:
        store.pop(key, None)


class RequestCacheMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = _store.set({})
        try:
            return self.get_response(request)
        finally:
            _store.reset(token)
