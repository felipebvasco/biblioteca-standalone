"""The cached count never hides rows (change 008): a title added within the cache time still
shows on the page, and the count is corrected from the rows."""

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.catalog import services as catalog
from apps.catalog.models import AgeRating
from apps.libraries.models import Library
from apps.libraries.tests.factories import make_member, make_person

pytestmark = pytest.mark.django_db


def test_a_new_title_is_listed_at_once_even_with_a_cached_count():
    library = Library.objects.get()
    member = make_person(1)
    make_member(member, library)
    client = APIClient()
    client.force_authenticate(member)
    staff = make_person(2)

    for title in ("Beta", "Gama"):
        catalog.create_book(
            library, created_by=staff, copies=1, title=title, authors="A", age_rating=AgeRating.FREE
        )
    first = client.get(reverse("books")).json()
    assert first["count"] == 2  # now cached

    catalog.create_book(
        library, created_by=staff, copies=1, title="Alfa", authors="A", age_rating=AgeRating.FREE
    )
    again = client.get(reverse("books")).json()
    titles = [row["title"] for row in again["results"]]
    assert titles == ["Alfa", "Beta", "Gama"]  # "Gama" is not cut off by the cached 2
    assert again["count"] == 3
