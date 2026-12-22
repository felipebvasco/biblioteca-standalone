"""Business rules of the catalog: books, copies and their per-library numbering."""

import secrets

from django.core.cache import cache
from django.db import transaction
from django.db.models import Max

from apps.libraries.models import Library

from . import covers
from .models import Book, ConditionSource, Copy, CopyConditionLog, Issue, Magazine

COVER_TOKEN_SECONDS = 3600


def stash_cover(jpeg: bytes) -> str:
    """Keep a looked-up cover until the book is saved; returns a token to claim it."""
    token = secrets.token_urlsafe(16)
    cache.set(f"cover:{token}", jpeg, COVER_TOKEN_SECONDS)
    return token


def stashed_cover(token: str) -> bytes | None:
    return cache.get(f"cover:{token}") if token else None


@transaction.atomic
def add_copies(item: Book | Issue, count: int, **copy_data) -> list[Copy]:
    """Create copies of a book or issue, numbered after the library's last registration
    number. Books and magazines share one sequence: the tombo registers everything.

    The library row is locked, so two people registering at once never get the same
    number, and numbers have no gaps (copies are never deleted, only deactivated).
    """
    if isinstance(item, Issue):
        library_id, owner = item.magazine.library_id, {"issue": item}
    else:
        library_id, owner = item.library_id, {"book": item}
    Library.objects.select_for_update(no_key=True).get(pk=library_id)
    last = Copy.objects.filter(library_id=library_id).aggregate(n=Max("registration_number"))
    start = (last["n"] or 0) + 1
    copies = [
        Copy.objects.create(
            library_id=library_id, registration_number=start + i, **owner, **copy_data
        )
        for i in range(count)
    ]
    CopyConditionLog.objects.bulk_create(
        CopyConditionLog(copy=c, condition=c.condition, source=ConditionSource.REGISTERED)
        for c in copies
    )
    return copies


@transaction.atomic
def create_book(
    library: Library,
    *,
    created_by,
    genres=(),
    cover_token: str = "",
    copies: int = 0,
    copy_data: dict | None = None,
    **fields,
) -> Book:
    book = Book.objects.create(library=library, created_by=created_by, **fields)
    book.genres.set(genres)
    jpeg = stashed_cover(cover_token)
    if jpeg:
        book.cover.save(f"book-{book.pk}.jpg", covers.as_file(jpeg, f"book-{book.pk}"))
    if copies:
        add_copies(book, copies, **(copy_data or {}))
    return book


@transaction.atomic
def create_magazine(library: Library, *, created_by, genres=(), **fields) -> Magazine:
    magazine = Magazine.objects.create(library=library, created_by=created_by, **fields)
    magazine.genres.set(genres)
    return magazine


@transaction.atomic
def create_issue(
    magazine: Magazine, *, copies: int = 0, copy_data: dict | None = None, **fields
) -> Issue:
    issue = Issue.objects.create(magazine=magazine, **fields)
    if copies:
        add_copies(issue, copies, **(copy_data or {}))
    return issue


def record_condition(
    copy: Copy, condition: str, *, source: str, by=None, loan=None, notes: str = ""
) -> CopyConditionLog:
    """Save the condition a copy was found in, and keep it in the copy's history.

    Pickups and returns are always recorded (even unchanged: "checked, still good");
    staff edits only when the condition changes.
    """
    previous = copy.condition
    if condition != previous:
        copy.condition = condition
        copy.save(update_fields=["condition"])
    return CopyConditionLog.objects.create(
        copy=copy,
        condition=condition,
        previous=previous,
        source=source,
        loan=loan,
        notes=notes,
        changed_by=by,
    )
