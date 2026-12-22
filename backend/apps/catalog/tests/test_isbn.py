from unittest import mock

import pytest
import requests

from apps.catalog import isbn

# Lookups are cached in the shared cache, a database table.
pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "value, expected",
    [
        ("978-85-359-0277-8", "9788535902778"),
        ("8535902775", "9788535902778"),  # ISBN-10 becomes ISBN-13
        ("0-306-40615-2", "9780306406157"),
        ("080442957X", "9780804429573"),
    ],
)
def test_normalize_valid(value, expected) -> None:
    assert isbn.normalize_isbn(value) == expected


@pytest.mark.parametrize("value", ["", "123", "9788535902771", "8535902776", "abcdefghij"])
def test_normalize_invalid(value) -> None:
    with pytest.raises(isbn.InvalidIsbn):
        isbn.normalize_isbn(value)


def fake(fields, categories=(), mature=False):
    return lambda code: {"fields": fields, "categories": list(categories), "mature": mature}


def test_lookup_merges_services_and_records_sources(monkeypatch) -> None:
    monkeypatch.setattr(
        isbn,
        "SERVICES",
        [
            ("a", "BrasilAPI", fake({"title": "Dom Casmurro", "publisher": "Ática"})),
            ("b", "Google Books", fake({"title": "Other", "pages": 200}, ["Fiction / Romance"])),
            ("c", "Open Library", fake({"classification": "869.3"})),
        ],
    )
    data = isbn.lookup("9788535902778")
    assert data["title"] == "Dom Casmurro"
    assert data["pages"] == 200
    assert data["classification"] == "869.3"
    assert data["sources"] == {
        "title": "BrasilAPI",
        "publisher": "BrasilAPI",
        "pages": "Google Books",
        "classification": "Open Library",
    }
    assert isbn.suggest_genre_names(data["categories"]) == ["Romance"]


def test_lookup_not_found_and_all_failing(monkeypatch) -> None:
    monkeypatch.setattr(isbn, "SERVICES", [("a", "A", lambda code: None)])
    assert isbn.lookup("9788535902778")["found"] is False

    def broken(code):
        raise requests.ConnectionError

    monkeypatch.setattr(isbn, "SERVICES", [("a", "A", broken), ("b", "B", broken)])
    with pytest.raises(isbn.LookupUnavailable):
        isbn.lookup("9780306406157")


def test_one_failing_service_does_not_stop_the_others(monkeypatch) -> None:
    def broken(code):
        raise requests.Timeout

    monkeypatch.setattr(
        isbn, "SERVICES", [("a", "A", broken), ("b", "B", fake({"title": "Livro"}))]
    )
    data = isbn.lookup("9788535902778")
    assert data["title"] == "Livro"
    assert data["unavailable"] == ["A"]


def test_incomplete_results_are_kept_only_briefly(monkeypatch) -> None:
    """A service failing (Google's daily limit) must not freeze the sparse data for a day."""
    calls = []

    def limited(code):
        calls.append(code)
        raise requests.HTTPError("429 Too Many Requests")

    monkeypatch.setattr(
        isbn, "SERVICES", [("a", "A", fake({"title": "O Pequeno Príncipe"})), ("g", "G", limited)]
    )
    with mock.patch.object(isbn.cache, "set") as cache_set:
        isbn.lookup("9788595081512")
    assert cache_set.call_args.args[2] == isbn.RETRY_SECONDS
    with mock.patch.object(isbn.cache, "set") as cache_set:
        monkeypatch.setattr(isbn, "SERVICES", [("a", "A", fake({"title": "Livro"}))])
        isbn.lookup("9788535902778")
    assert cache_set.call_args.args[2] == isbn.CACHE_SECONDS


def test_zero_pages_means_unknown() -> None:
    assert isbn._clean({"title": "O Pequeno Príncipe", "pages": 0, "year": None}) == {
        "title": "O Pequeno Príncipe"
    }


def test_google_parser() -> None:
    response = mock.Mock(status_code=200)
    response.json.return_value = {
        "items": [
            {
                "volumeInfo": {
                    "title": "It",
                    "authors": ["Stephen King"],
                    "publishedDate": "2014-07-15",
                    "categories": ["Fiction / Horror"],
                    "maturityRating": "MATURE",
                    "imageLinks": {"thumbnail": "http://books.google.com/x.jpg"},
                }
            }
        ]
    }
    with mock.patch.object(isbn.requests, "get", return_value=response):
        result = isbn.from_google("9788581050393")
    assert result["fields"]["authors"] == "Stephen King"
    assert result["fields"]["year"] == 2014
    assert result["fields"]["cover_url"].startswith("https://")
    assert result["mature"] is True


def test_suggestions_map_categories_to_genres() -> None:
    names = isbn.suggest_genre_names(["Fiction / Mystery & Detective / General", "Thrillers"])
    assert names == ["Policial", "Suspense"]
