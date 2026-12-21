"""ISBN validation and book data lookup.

Asks BrasilAPI, Google Books and Open Library, in that order. The first service that
knows the book provides its data; later ones only fill fields still empty (Open Library
often brings the Dewey number, Google the categories). Each field remembers its source,
so staff know what to check. Lookups run on the server: the browser only talks to us.
"""

import logging
import re

import requests
from django.conf import settings
from django.core.cache import cache
from django.utils.html import strip_tags

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 6
CACHE_SECONDS = 24 * 3600
# When a service failed (e.g. Google's daily limit), try again soon instead of keeping
# the incomplete result for a day.
RETRY_SECONDS = 10 * 60
FIELDS = [
    "title",
    "subtitle",
    "authors",
    "publisher",
    "year",
    "pages",
    "language",
    "synopsis",
    "classification",
    "cover_url",
]


class InvalidIsbn(ValueError):
    pass


def normalize_isbn(value: str) -> str:
    """Digits of a valid ISBN-10 or ISBN-13, always returned as ISBN-13."""
    raw = re.sub(r"[^0-9Xx]", "", value or "").upper()
    if len(raw) == 10:
        if not _valid_isbn10(raw):
            raise InvalidIsbn(value)
        raw = "978" + raw[:9]
        return raw + _isbn13_check_digit(raw)
    if len(raw) == 13 and raw.isdigit() and raw[-1] == _isbn13_check_digit(raw[:12]):
        return raw
    raise InvalidIsbn(value)


def _valid_isbn10(raw: str) -> bool:
    if not raw[:9].isdigit() or not (raw[9].isdigit() or raw[9] == "X"):
        return False
    total = sum((10 - i) * int(c) for i, c in enumerate(raw[:9]))
    total += 10 if raw[9] == "X" else int(raw[9])
    return total % 11 == 0


def _isbn13_check_digit(first12: str) -> str:
    total = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(first12))
    return str((10 - total % 10) % 10)


def _year(text) -> int | None:
    match = re.search(r"\b(1[5-9]\d\d|20\d\d)\b", str(text or ""))
    return int(match.group(1)) if match else None


def _clean(data: dict) -> dict:
    """Drop empty values. Services report unknown page counts as 0 (BrasilAPI for e-books)."""
    return {
        k: v for k, v in data.items() if v not in (None, "", []) and not (k == "pages" and not v)
    }


def _get_json(url: str, **params):
    response = requests.get(url, params=params or None, timeout=TIMEOUT_SECONDS)
    if response.status_code in (400, 404):
        return None
    response.raise_for_status()
    return response.json()


def from_brasilapi(isbn: str) -> dict | None:
    data = _get_json(f"https://brasilapi.com.br/api/isbn/v1/{isbn}")
    if not data or not data.get("title"):
        return None
    return {
        "fields": _clean(
            {
                "title": data.get("title"),
                "subtitle": data.get("subtitle"),
                "authors": "; ".join(data.get("authors") or []),
                "publisher": data.get("publisher"),
                "year": _year(data.get("year")),
                "pages": data.get("page_count"),
                "synopsis": data.get("synopsis"),
                "cover_url": data.get("cover_url"),
            }
        ),
        "categories": data.get("subjects") or [],
        "mature": False,
    }


def from_google(isbn: str) -> dict | None:
    params = {"q": f"isbn:{isbn}"}
    if settings.GOOGLE_BOOKS_API_KEY:
        params["key"] = settings.GOOGLE_BOOKS_API_KEY
    data = _get_json("https://www.googleapis.com/books/v1/volumes", **params)
    items = (data or {}).get("items") or []
    if not items:
        return None
    info = items[0].get("volumeInfo") or {}
    cover = (info.get("imageLinks") or {}).get("thumbnail", "")
    return {
        "fields": _clean(
            {
                "title": info.get("title"),
                "subtitle": info.get("subtitle"),
                "authors": "; ".join(info.get("authors") or []),
                "publisher": info.get("publisher"),
                "year": _year(info.get("publishedDate")),
                "pages": info.get("pageCount"),
                "language": info.get("language"),
                "synopsis": strip_tags(info.get("description") or ""),
                "cover_url": cover.replace("http://", "https://"),
            }
        ),
        "categories": info.get("categories") or [],
        "mature": info.get("maturityRating") == "MATURE",
    }


def from_open_library(isbn: str) -> dict | None:
    data = _get_json(
        "https://openlibrary.org/api/books", bibkeys=f"ISBN:{isbn}", format="json", jscmd="data"
    )
    book = (data or {}).get(f"ISBN:{isbn}")
    if not book:
        return None
    dewey = ((book.get("classifications") or {}).get("dewey_decimal_class") or [""])[0]
    return {
        "fields": _clean(
            {
                "title": book.get("title"),
                "subtitle": book.get("subtitle"),
                "authors": "; ".join(a.get("name", "") for a in book.get("authors") or []),
                "publisher": "; ".join(p.get("name", "") for p in book.get("publishers") or []),
                "year": _year(book.get("publish_date")),
                "pages": book.get("number_of_pages"),
                "classification": dewey,
                "cover_url": (book.get("cover") or {}).get("large", ""),
            }
        ),
        # Its subject lists are long and loose: too noisy to suggest genres from.
        "categories": [],
        "mature": False,
    }


SERVICES = [
    ("brasilapi", "BrasilAPI", from_brasilapi),
    ("google", "Google Books", from_google),
    ("openlibrary", "Open Library", from_open_library),
]


class LookupUnavailable(Exception):
    """Every service failed (network errors), so 'not found' would be misleading."""


def lookup(isbn: str) -> dict:
    """Merged data, with `sources` naming where each field came from, `found` (a title was
    found) and `unavailable` (services that failed, so data may be missing)."""
    cached = cache.get(f"isbn:{isbn}")
    if cached is not None:
        return cached

    fields: dict = {}
    sources: dict = {}
    categories: list[str] = []
    mature = False
    unavailable: list[str] = []
    for _key, label, fetch in SERVICES:
        try:
            result = fetch(isbn)
        except (requests.RequestException, ValueError):
            logger.warning("ISBN lookup failed at %s", label, exc_info=True)
            unavailable.append(label)
            continue
        if not result:
            continue
        for field, value in result["fields"].items():
            if field not in fields:
                fields[field] = value
                sources[field] = label
        categories += result["categories"]
        mature = mature or result["mature"]

    if len(unavailable) == len(SERVICES):
        raise LookupUnavailable
    found = bool(fields.get("title"))
    data = {
        "isbn": isbn,
        **(fields if found else {}),
        "sources": sources if found else {},
        "categories": categories if found else [],
        "mature": mature,
        "found": found,
        "unavailable": unavailable,
    }
    cache.set(f"isbn:{isbn}", data, RETRY_SECONDS if unavailable else CACHE_SECONDS)
    return data


# Words in the services' categories (English or Portuguese) that suggest a standard genre.
GENRE_KEYWORDS = {
    "Romance": ["romance", "love"],
    "Aventura": ["adventure", "aventura"],
    "Policial": ["detective", "crime", "mystery", "policial", "criminal"],
    "Suspense": ["thriller", "suspense"],
    "Terror": ["horror", "terror"],
    "Fantasia": ["fantasy", "fantasia"],
    "Ficção científica": ["science fiction", "ficção científica", "sci-fi"],
    "Drama": ["drama"],
    "Humor": ["humor", "comedy", "humour"],
    "Poesia": ["poetry", "poesia", "poems"],
    "Biografia": ["biography", "autobiography", "biografia", "memoir"],
    "História": ["history", "história", "historical"],
    "Autoajuda": ["self-help", "autoajuda"],
    "Religião": ["religion", "religião", "bible", "spirituality"],
    "Infantil": ["juvenile fiction", "children", "infantil"],
    "Juvenil": ["young adult", "juvenil"],
    "Didático": ["textbook", "study aids", "didático", "education"],
    "Quadrinhos": ["comics", "graphic novel", "quadrinhos", "manga"],
}


def suggest_genre_names(categories: list[str]) -> list[str]:
    text = " | ".join(categories).lower()
    return [name for name, words in GENRE_KEYWORDS.items() if any(w in text for w in words)]
