"""Pagination whose count stops at a cap.

An exact COUNT of a large filtered list (a million audit events, every available title)
costs more than the page itself. Past the cap the response says so (count_capped) and the
screen asks for a narrower search or filter.

The count of a given list (same filters, same search) is also kept for COUNT_SECONDS: the
first page of the catalog is opened all the time, and turning pages repeats the count. A
title added or lent shows up in the count within that time. The rows themselves are always
current: a page is never cut short by a cached count, and a count found short on the page
is corrected."""

import hashlib

from django.core.cache import cache
from django.core.paginator import Paginator
from django.utils.functional import cached_property
from rest_framework.pagination import PageNumberPagination

COUNT_SECONDS = 60


class CappedPagination(PageNumberPagination):
    count_cap = 10_000

    def django_paginator_class(self, object_list, per_page, **kwargs):
        cap = self.count_cap

        class _Capped(Paginator):
            @cached_property
            def count(self) -> int:
                rows = self.object_list.order_by()  # the order does not change a count
                sql = str(rows.query).encode()
                key = f"count:{cap}:" + hashlib.blake2b(sql, digest_size=16).hexdigest()
                found = cache.get(key)
                if found is None:
                    found = rows[: cap + 1].count()
                    cache.set(key, found, COUNT_SECONDS)
                return found

            def page(self, number):
                """The rows are read as they are now, never cut by the cached count (a title
                added within COUNT_SECONDS would drop the last one); a count found short is
                corrected from them."""
                number = self.validate_number(number)
                bottom = (number - 1) * self.per_page
                rows = list(self.object_list[bottom : bottom + self.per_page])
                if bottom + len(rows) > self.count:
                    self.__dict__["count"] = bottom + len(rows)
                    self.__dict__.pop("num_pages", None)
                return self._get_page(rows, number, self)

        return _Capped(object_list, per_page, **kwargs)

    def get_paginated_response(self, data):
        response = super().get_paginated_response(data)
        capped = self.page.paginator.count > self.count_cap
        response.data["count_capped"] = capped
        if capped:
            response.data["count"] = self.count_cap
        return response


def fill_page(page, annotated, fields: tuple[str, ...]) -> list:
    """Per-row values (subqueries) for the rows of one page only, in one query: the page is
    read without them, so neither its COUNT nor its ORDER BY computes them for every row."""
    page = list(page or [])
    values = {
        row["pk"]: row
        for row in annotated.filter(pk__in=[item.pk for item in page]).values("pk", *fields)
    }
    for item in page:
        for field in fields:
            setattr(item, field, values.get(item.pk, {}).get(field, 0))
    return page
