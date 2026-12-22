from django.db import transaction
from django.db.models import Count, Exists, IntegerField, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils.translation import gettext as _
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.audit.log import record
from apps.audit.models import Action
from apps.core.pagination import CappedPagination, fill_page
from apps.libraries.access import STAFF_ROLES, HasLibraryRole, staff_role_in
from apps.libraries.models import StaffRole
from apps.libraries.views import LibraryScopedMixin

from . import covers, isbn, services
from .models import AgeRating, Book, ConditionSource, Copy, CopyCondition, Genre
from .serializers import (
    BookDetailSerializer,
    BookListSerializer,
    BookWriteSerializer,
    CopyCreateSerializer,
    CopySerializer,
    CopyUpdateSerializer,
    GenreSerializer,
    genres_for,
)


def error(code: str, detail: str, http_status: int = status.HTTP_400_BAD_REQUEST) -> Response:
    return Response({"code": code, "detail": detail}, status=http_status)


class StaffMixin(LibraryScopedMixin):
    """Any staff role of the library (worker, manager, owner) manages the catalog."""

    permission_classes = [IsAuthenticated, HasLibraryRole]
    allowed_roles = STAFF_ROLES

    def get_book(self) -> Book:
        return get_object_or_404(Book, pk=self.kwargs["book_id"], library=self.get_library())


def my_open_loans(user, **copy_filter) -> list:
    """The person's open requests and loans among the given copies (for the borrow button)."""
    from apps.loans.models import Loan, open_loan_q

    return list(
        Loan.objects.filter(member=user, **copy_filter)
        .filter(open_loan_q())
        .values("id", "status", "hold_until", "due_date", "copy__issue_id")
    )


def my_reservations(user, **item_filter) -> dict:
    """The person's places in line among the given items, keyed by book or issue id."""
    from apps.loans.models import Reservation, ReservationStatus
    from apps.loans.services import borrow_block, position_in_line

    found = {}
    for reservation in Reservation.objects.filter(
        member=user, status=ReservationStatus.WAITING, **item_filter
    ).select_related("book__library", "issue__magazine__library"):
        block = borrow_block(user, reservation.item)
        found[reservation.book_id or reservation.issue_id] = {
            "id": reservation.id,
            "position": position_in_line(reservation),
            "blocked": {"code": block.code, "message": str(block.message)} if block else None,
        }
    return found


def queue_length(item_filter: dict) -> int:
    from apps.loans.models import Reservation, ReservationStatus

    return Reservation.objects.filter(status=ReservationStatus.WAITING, **item_filter).count()


def serve_line(item) -> None:
    """A copy may have become free: hold it for the first person in line who can take it."""
    from apps.loans.services import offer_free_copies

    offer_free_copies(item)


def loan_summary(loan: dict | None) -> dict | None:
    if loan is None:
        return None
    return {k: loan[k] for k in ("id", "status", "hold_until", "due_date")}


def free_copy_q() -> Q:
    """A copy anyone could take now: in good condition and not held by an open loan.
    NOT EXISTS uses the loan's copy index, row by row (no scan of every open loan)."""
    from apps.loans.models import Loan, open_loan_q

    held = Loan.objects.filter(copy=OuterRef("pk")).filter(open_loan_q())
    return Q(condition=CopyCondition.GOOD) & ~Exists(held)


def count_copies(copies, field: str) -> Coalesce:
    """COUNT of these copies per row of the outer query, as a correlated subquery: computed
    only for the rows shown (a page), never for the whole catalog."""
    counted = copies.order_by().values(field).annotate(n=Count("id")).values("n")[:1]
    return Coalesce(Subquery(counted, output_field=IntegerField()), 0)


def with_copy_counts(queryset):
    active = Copy.objects.filter(book=OuterRef("pk"), is_active=True)
    return queryset.annotate(
        copies_total=count_copies(active, "book"),
        copies_available=count_copies(active.filter(free_copy_q()), "book"),
    )


def has_free_copy(**outer) -> Exists:
    """For the "available now" filter: `book=OuterRef("pk")` or `issue__magazine=...`."""
    return Exists(Copy.objects.filter(is_active=True, **outer).filter(free_copy_q()))


# --- ISBN lookup (staff) -------------------------------------------------------------


class IsbnLookup(StaffMixin, APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "isbn"

    def get(self, request: Request, value: str) -> Response:
        try:
            code = isbn.normalize_isbn(value)
        except isbn.InvalidIsbn:
            return error("invalid_isbn", _("Enter a valid ISBN (10 or 13 digits)."))
        existing = Book.objects.filter(library=self.get_library(), isbn=code).first()
        try:
            data = isbn.lookup(code)
        except isbn.LookupUnavailable:
            return error(
                "lookup_unavailable",
                _("The book lookup services are not responding. Fill in the data by hand."),
                status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if not data["found"]:
            return Response(
                {
                    "isbn": code,
                    "found": False,
                    "unavailable": data["unavailable"],
                    "existing_book_id": existing.pk if existing else None,
                    "detail": _("No service knows this ISBN. Fill in the data by hand."),
                }
            )

        data = dict(data)
        cover_token = ""
        if data.get("cover_url"):
            try:
                cover_token = services.stash_cover(covers.download(data["cover_url"]))
            except (covers.InvalidImage, OSError, ValueError):
                cover_token = ""
        names = isbn.suggest_genre_names(data.pop("categories"))
        suggested = Genre.objects.filter(library__isnull=True, name_pt__in=names, is_active=True)
        return Response(
            {
                **{k: v for k, v in data.items() if k not in ("cover_url", "mature")},
                "found": True,
                "existing_book_id": existing.pk if existing else None,
                "cover_token": cover_token,
                "suggested_genre_ids": list(suggested.values_list("id", flat=True)),
                # Google's "mature" flag only suggests 18+; staff always decide.
                "age_rating_hint": AgeRating.AGE_18 if data.get("mature") else "",
            }
        )


class StashedCover(StaffMixin, APIView):
    """Preview of a looked-up cover before the book is saved."""

    def get(self, request: Request, token: str):
        from django.http import HttpResponse

        jpeg = services.stashed_cover(token)
        if jpeg is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return HttpResponse(jpeg, content_type="image/jpeg")


# --- Books ------------------------------------------------------------------------------


def local_only_impact(items) -> dict:
    """For the warning in the staff form: what a reading-only rule would cancel."""
    from apps.loans.services import local_only_impact as impact

    requests, lines = impact(items)
    return {"requests": requests, "lines": lines}


def local_only_now(item, data: dict) -> bool:
    """Whether this change moves a book or magazine title to a reading-only profile."""
    if "rule_profile" not in data:
        return False
    new = data["rule_profile"]
    old = item.rule_profile if item.rule_profile_id else None
    was_local = old is not None and old.is_active and old.local_only
    return new is not None and new.local_only and not was_local


class BookPagination(PageNumberPagination):
    page_size = 24


class CatalogPagination(CappedPagination):
    """The catalog's own lists: 24 per page, counted up to 100 pages (members search or
    filter long before page 100)."""

    page_size = 24
    count_cap = 2_400


class BookListCreate(LibraryScopedMixin, APIView):
    """Anyone logged in browses a library's catalog (choosing a library before joining);
    staff also see deactivated books and create new ones."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        library = self.get_library()
        is_staff = staff_role_in(request.user, library) is not None
        books = (
            Book.objects.filter(library=library)
            .select_related("rule_profile", "library")
            .prefetch_related("genres")
        )
        if not (is_staff and request.query_params.get("inactive") == "1"):
            books = books.filter(is_active=True)
        params = request.query_params
        query = params.get("q", "").strip()
        if query:
            digits = "".join(c for c in query if c.isdigit())
            # Each text column has a trigram index, so PostgreSQL combines them (BitmapOr).
            match = (
                Q(title__icontains=query)
                | Q(subtitle__icontains=query)
                | Q(authors__icontains=query)
                | Q(publisher__icontains=query)
            )
            # Genres (a short list) are matched first; only a matching genre adds its books.
            genres = list(
                Genre.objects.filter(
                    Q(name_pt__icontains=query) | Q(name_en__icontains=query)
                ).values_list("pk", flat=True)
            )
            if genres:
                tagged = Book.genres.through.objects.filter(genre__in=genres)
                match |= Q(pk__in=tagged.values("book_id"))
            if len(digits) >= 10:
                match |= Q(isbn__contains=digits)
            books = books.filter(match)
        if params.get("genre", "").isdigit():
            books = books.filter(
                Exists(
                    Book.genres.through.objects.filter(book=OuterRef("pk"), genre=params["genre"])
                )
            )
        if params.get("age_max") in {c.value for c in AgeRating}:
            limit = AgeRating.minimum_age(params["age_max"])
            allowed = [c.value for c in AgeRating if AgeRating.minimum_age(c.value) <= limit]
            books = books.filter(age_rating__in=allowed)
        if params.get("available") == "1":
            # Available to borrow: a free copy, and not for reading at the library only.
            books = books.filter(has_free_copy(book=OuterRef("pk"))).exclude(
                rule_profile__is_active=True, rule_profile__local_only=True
            )
        paginator = CatalogPagination()
        page = paginator.paginate_queryset(books.order_by("title", "id"), request, view=self)
        page = fill_page(
            page, with_copy_counts(Book.objects.all()), ("copies_total", "copies_available")
        )
        data = BookListSerializer(page, many=True, context={"request": request}).data
        response = paginator.get_paginated_response(data)
        response.data["library"] = {
            "id": library.pk,
            "name": library.brand_name,
            "is_staff": is_staff,
        }
        return response

    def post(self, request: Request) -> Response:
        library = self.get_library()
        if staff_role_in(request.user, library) is None:
            return Response(status=status.HTTP_403_FORBIDDEN)
        serializer = BookWriteSerializer(data=request.data, context={"library": library})
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        data.pop("is_active", None)
        copy_data = {
            "acquisition": data.pop("acquisition"),
            "acquired_on": data.pop("acquired_on", None),
        }
        book = services.create_book(library, created_by=request.user, copy_data=copy_data, **data)
        record(
            Action.BOOK_CREATED,
            request=request._request,
            library=library,
            target=book,
            copies=data.get("copies", 0),
        )
        book = with_copy_counts(Book.objects.filter(pk=book.pk)).get()
        return Response(
            BookDetailSerializer(book, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class BookDetail(LibraryScopedMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get_book(self, request: Request) -> Book:
        library = self.get_library()
        books = Book.objects.filter(library=library)
        if staff_role_in(request.user, library) is None:
            books = books.filter(is_active=True)
        return get_object_or_404(with_copy_counts(books), pk=self.kwargs["book_id"])

    def get(self, request: Request, book_id: int) -> Response:
        book = self.get_book(request)
        data = BookDetailSerializer(book, context={"request": request}).data
        mine = my_open_loans(request.user, copy__book=book)
        data["my_loan"] = loan_summary(mine[0] if mine else None)
        data["my_reservation"] = my_reservations(request.user, book=book).get(book.id)
        if staff_role_in(request.user, book.library) is not None:
            data["queue_length"] = queue_length({"book": book})
            data["local_only_impact"] = local_only_impact([book])
        return Response(data)

    def patch(self, request: Request, book_id: int) -> Response:
        library = self.get_library()
        if staff_role_in(request.user, library) is None:
            return Response(status=status.HTTP_403_FORBIDDEN)
        book = self.get_book(request)
        was_active = book.is_active
        serializer = BookWriteSerializer(
            book, data=request.data, partial=True, context={"library": library}
        )
        serializer.is_valid(raise_exception=True)
        data = {
            k: v
            for k, v in serializer.validated_data.items()
            if k not in ("cover_token", "copies", "acquisition", "acquired_on")
        }
        genres = data.pop("genres", None)
        became_local_only = local_only_now(book, data)
        with transaction.atomic():
            for field, value in data.items():
                setattr(book, field, value)
            book.save()
            if genres is not None:
                book.genres.set(genres)
            if became_local_only:
                from apps.loans.services import cancel_local_only

                cancel_local_only([book])
        if was_active != book.is_active:
            action = Action.BOOK_REACTIVATED if book.is_active else Action.BOOK_DEACTIVATED
        else:
            action = Action.BOOK_UPDATED
        record(action, request=request._request, library=library, target=book, fields=sorted(data))
        return Response(
            BookDetailSerializer(self.get_book(request), context={"request": request}).data
        )


class BookCover(StaffMixin, APIView):
    parser_classes = [MultiPartParser]

    def post(self, request: Request, book_id: int) -> Response:
        book = self.get_book()
        upload = request.FILES.get("cover")
        if upload is None:
            return error("cover_required", _("Choose an image file."))
        try:
            jpeg = covers.to_jpeg(upload.read(covers.MAX_BYTES + 1))
        except covers.InvalidImage:
            return error("invalid_image", _("Use a JPEG, PNG or WebP image up to 5 MB."))
        old = book.cover.name
        book.cover.save(f"book-{book.pk}.jpg", covers.as_file(jpeg, f"book-{book.pk}"))
        if old and old != book.cover.name:
            book.cover.storage.delete(old)
        record(
            Action.BOOK_UPDATED,
            request=request._request,
            library=book.library,
            target=book,
            fields=["cover"],
        )
        return Response({"cover_url": book.cover.url})

    def delete(self, request: Request, book_id: int) -> Response:
        book = self.get_book()
        if book.cover:
            book.cover.delete(save=True)
            record(
                Action.BOOK_UPDATED,
                request=request._request,
                library=book.library,
                target=book,
                fields=["cover"],
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- Copies (staff) ----------------------------------------------------------------------


class CopyListCreate(StaffMixin, APIView):
    def get(self, request: Request, book_id: int) -> Response:
        copies = self.get_book().copies.order_by("registration_number")
        return Response(CopySerializer(copies, many=True).data)

    def post(self, request: Request, book_id: int) -> Response:
        book = self.get_book()
        serializer = CopyCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        copies = services.add_copies(book, data.pop("count"), **data)
        record(
            Action.COPIES_ADDED,
            request=request._request,
            library=book.library,
            target=book,
            numbers=[c.registration_number for c in copies],
        )
        serve_line(book)
        return Response(CopySerializer(copies, many=True).data, status=status.HTTP_201_CREATED)


class CopyDetail(StaffMixin, APIView):
    def patch(self, request: Request, copy_id: int) -> Response:
        copy = get_object_or_404(Copy, pk=copy_id, library=self.get_library())
        before = {"condition": copy.condition, "is_active": copy.is_active}
        serializer = CopyUpdateSerializer(copy, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        if data.get("is_active") is False and copy.is_active:
            from apps.loans.models import Loan, open_loan_q

            if Loan.objects.filter(copy=copy).filter(open_loan_q()).exists():
                return error(
                    "copy_on_loan",
                    _(
                        "This copy is on loan or waiting for pickup. "
                        "Deactivate it after it returns."
                    ),
                )
        condition = data.pop("condition", None)
        with transaction.atomic():
            for field, value in data.items():
                setattr(copy, field, value)
            copy.save()
            if condition is not None and condition != copy.condition:
                services.record_condition(
                    copy, condition, source=ConditionSource.MANUAL, by=request.user
                )
        after = {"condition": copy.condition, "is_active": copy.is_active}
        changes = {k: [before[k], after[k]] for k in before if before[k] != after[k]}
        record(
            Action.COPY_UPDATED,
            request=request._request,
            library=copy.library,
            target=copy,
            changes=changes,
        )
        if changes:
            serve_line(copy.book if copy.book_id else copy.issue)
        return Response(CopySerializer(copy).data)


class CopyHistory(StaffMixin, APIView):
    """Every condition the copy was found in, newest first, with who and on which loan."""

    def get(self, request: Request, copy_id: int) -> Response:
        copy = get_object_or_404(Copy, pk=copy_id, library=self.get_library())
        entries = copy.condition_log.select_related("changed_by", "loan__member")
        return Response(
            [
                {
                    "id": e.id,
                    "condition": e.condition,
                    "previous": e.previous,
                    "source": e.source,
                    "source_display": e.get_source_display(),
                    "notes": e.notes,
                    "changed_by": e.changed_by.full_name if e.changed_by else "",
                    "member": e.loan.member.full_name if e.loan else "",
                    "created_at": e.created_at,
                }
                for e in entries
            ]
        )


# --- Genres ----------------------------------------------------------------------------------


class GenreListCreate(LibraryScopedMixin, APIView):
    """Standard genres plus the library's own. Managers and owners add genres."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        genres = Genre.objects.filter(genres_for(self.get_library()), is_active=True)
        return Response(GenreSerializer(sorted(genres, key=lambda g: g.name), many=True).data)

    def post(self, request: Request) -> Response:
        library = self.get_library()
        if staff_role_in(request.user, library) not in {StaffRole.OWNER, StaffRole.MANAGER}:
            return Response(status=status.HTTP_403_FORBIDDEN)
        serializer = GenreSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        name_pt = serializer.validated_data["name_pt"].strip()
        duplicate = Genre.objects.filter(genres_for(library), name_pt__iexact=name_pt).exists()
        if duplicate:
            return Response(
                {"name_pt": [_("This genre already exists.")]}, status=status.HTTP_400_BAD_REQUEST
            )
        with transaction.atomic():
            genre = serializer.save(library=library, name_pt=name_pt)
            record(Action.GENRE_CREATED, request=request._request, library=library, target=genre)
        return Response(GenreSerializer(genre).data, status=status.HTTP_201_CREATED)
