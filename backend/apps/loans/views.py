from datetime import datetime, time, timedelta

from django.core.cache import cache
from django.db import transaction
from django.db.models import Count, F, Min, Q
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.log import record
from apps.audit.models import Action
from apps.catalog.models import Book, Copy, CopyCondition, Issue, Magazine
from apps.core.pagination import COUNT_SECONDS, fill_page
from apps.fines.serializers import FINE_RELATED, StaffFineSerializer
from apps.fines.services import unsettled_fines
from apps.libraries import cards
from apps.libraries.access import STAFF_ROLES, HasLibraryRole
from apps.libraries.models import LibraryMember, MemberBlock, StaffRole
from apps.libraries.serializers import MemberBlockSerializer
from apps.libraries.services import RuleViolation
from apps.libraries.views import LibraryScopedMixin, rule_error

from . import exports, services
from .models import (
    Loan,
    LoanRuleProfile,
    LoanStatus,
    Reservation,
    ReservationEnd,
    ReservationStatus,
    open_loan_q,
)
from .serializers import (
    LOAN_RELATED,
    RESERVATION_RELATED,
    CheckSerializer,
    LoanProfileSerializer,
    LoanSerializer,
    LoanSettingsSerializer,
    ReservationSerializer,
    StaffLoanSerializer,
    StaffReservationSerializer,
    item_dict,
)


def loans_qs():
    return Loan.objects.select_related(*LOAN_RELATED)


# --- Members ------------------------------------------------------------------------------


class RequestBookLoan(LibraryScopedMixin, APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, book_id: int) -> Response:
        book = get_object_or_404(Book, pk=book_id, library=self.get_library())
        return _request(request, book)


class RequestIssueLoan(LibraryScopedMixin, APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, issue_id: int) -> Response:
        issue = get_object_or_404(
            Issue.objects.select_related("magazine"),
            pk=issue_id,
            magazine__library=self.get_library(),
        )
        return _request(request, issue)


def _request(request: Request, item) -> Response:
    try:
        loan = services.request_loan(request.user, item)
    except RuleViolation as exc:
        return rule_error(exc)
    record(Action.LOAN_REQUESTED, request=request._request, library=loan.library, target=loan)
    return Response(LoanSerializer(loans_qs().get(pk=loan.pk)).data, status=status.HTTP_201_CREATED)


class MyLoans(APIView):
    """The logged-in person's loans in every library: current (requests and loans) or past."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        loans = loans_qs().filter(member=request.user)
        if request.query_params.get("scope") == "history":
            loans = loans.exclude(open_loan_q()).order_by("-requested_at")[:200]
        else:
            loans = loans.filter(open_loan_q()).order_by("due_date", "hold_until")
        return Response(LoanSerializer(loans, many=True).data)


class RenewLoan(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, loan_id: int) -> Response:
        try:
            loan = services.renew(loan_id, request.user)
        except Loan.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)
        except RuleViolation as exc:
            return rule_error(exc)
        record(
            Action.LOAN_RENEWED,
            request=request._request,
            library=loan.library,
            target=loan,
            due_date=str(loan.due_date),
        )
        return Response(LoanSerializer(loans_qs().get(pk=loan.pk)).data)


class CancelMyRequest(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, loan_id: int) -> Response:
        loan = get_object_or_404(Loan, pk=loan_id, member=request.user)
        try:
            services.cancel_request(loan)
        except RuleViolation as exc:
            return rule_error(exc)
        record(Action.LOAN_CANCELLED, request=request._request, library=loan.library, target=loan)
        return Response(status=status.HTTP_204_NO_CONTENT)


def reservations_qs():
    return Reservation.objects.select_related(*RESERVATION_RELATED)


def _book(view, book_id: int) -> Book:
    return get_object_or_404(Book, pk=book_id, library=view.get_library())


def _issue(view, issue_id: int) -> Issue:
    return get_object_or_404(
        Issue.objects.select_related("magazine__library"),
        pk=issue_id,
        magazine__library=view.get_library(),
    )


class ReserveBook(LibraryScopedMixin, APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, book_id: int) -> Response:
        return _reserve(request, _book(self, book_id))


class ReserveIssue(LibraryScopedMixin, APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, issue_id: int) -> Response:
        return _reserve(request, _issue(self, issue_id))


def _reserve(request: Request, item) -> Response:
    try:
        reservation = services.reserve(request.user, item)
    except RuleViolation as exc:
        return rule_error(exc)
    record(
        Action.RESERVATION_CREATED,
        request=request._request,
        library=reservation.library,
        target=reservation,
    )
    data = ReservationSerializer(reservations_qs().get(pk=reservation.pk)).data
    return Response(data, status=status.HTTP_201_CREATED)


class MyReservations(APIView):
    """The logged-in person's places in line, in every library."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        waiting = reservations_qs().filter(member=request.user, status=ReservationStatus.WAITING)
        return Response(ReservationSerializer(waiting, many=True).data)


class LeaveLine(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, reservation_id: int) -> Response:
        reservation = get_object_or_404(Reservation, pk=reservation_id, member=request.user)
        try:
            services.cancel_reservation(reservation, ReservationEnd.MEMBER)
        except RuleViolation as exc:
            return rule_error(exc)
        record(
            Action.RESERVATION_CANCELLED,
            request=request._request,
            library=reservation.library,
            target=reservation,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class LoanRules(LibraryScopedMixin, APIView):
    """Anyone logged in reads a library's rules; owners and managers change them."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        return Response(LoanSettingsSerializer(services.settings_for(self.get_library())).data)

    def patch(self, request: Request) -> Response:
        library = self.get_library()
        from apps.libraries.access import staff_role_in

        if staff_role_in(request.user, library) not in {StaffRole.OWNER, StaffRole.MANAGER}:
            return Response(status=status.HTTP_403_FORBIDDEN)
        rules = services.settings_for(library)
        serializer = LoanSettingsSerializer(rules, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        # Only what changed, before → after (the form sends every field each time).
        changes = {
            field: [getattr(rules, field), value]
            for field, value in serializer.validated_data.items()
            if getattr(rules, field) != value
        }
        serializer.save()
        if changes:
            record(
                Action.LOAN_SETTINGS_UPDATED,
                request=request._request,
                library=library,
                target=rules,
                changes=changes,
            )
        return Response(serializer.data)


def profiles_qs(library):
    """The library's profiles, with how many active books and magazine titles use each."""
    return (
        LoanRuleProfile.objects.filter(library=library, is_active=True)
        .annotate(
            items=Count("books", filter=Q(books__is_active=True), distinct=True)
            + Count("magazines", filter=Q(magazines__is_active=True), distinct=True)
        )
        .order_by("name")
    )


def profile_items(profile: LoanRuleProfile) -> list:
    """Everything lent under a profile: its books and the issues of its magazine titles."""
    books = list(Book.objects.filter(rule_profile=profile, is_active=True))
    issues = list(
        Issue.objects.filter(
            magazine__rule_profile=profile, magazine__is_active=True
        ).select_related("magazine")
    )
    return books + issues


class LoanProfileMixin(LibraryScopedMixin):
    """Staff read the profiles (to pick one for a book); owners and managers change them."""

    permission_classes = [IsAuthenticated, HasLibraryRole]
    allowed_roles = STAFF_ROLES

    def can_edit(self, request: Request, library) -> bool:
        from apps.libraries.access import staff_role_in

        return staff_role_in(request.user, library) in {StaffRole.OWNER, StaffRole.MANAGER}


class LoanProfileList(LoanProfileMixin, APIView):
    def get(self, request: Request) -> Response:
        return Response(LoanProfileSerializer(profiles_qs(self.get_library()), many=True).data)

    def post(self, request: Request) -> Response:
        library = self.get_library()
        if not self.can_edit(request, library):
            return Response(status=status.HTTP_403_FORBIDDEN)
        serializer = LoanProfileSerializer(data=request.data, context={"library": library})
        serializer.is_valid(raise_exception=True)
        profile = serializer.save(library=library)
        record(
            Action.LOAN_PROFILE_CREATED,
            request=request._request,
            library=library,
            target=profile,
            **serializer.validated_data,
        )
        return Response(
            LoanProfileSerializer(profiles_qs(library).get(pk=profile.pk)).data,
            status=status.HTTP_201_CREATED,
        )


class LoanProfileDetail(LoanProfileMixin, APIView):
    def get_profile(self, library, profile_id: int) -> LoanRuleProfile:
        return get_object_or_404(LoanRuleProfile, pk=profile_id, library=library, is_active=True)

    def patch(self, request: Request, profile_id: int) -> Response:
        library = self.get_library()
        if not self.can_edit(request, library):
            return Response(status=status.HTTP_403_FORBIDDEN)
        profile = self.get_profile(library, profile_id)
        was_local = profile.local_only
        serializer = LoanProfileSerializer(
            profile, data=request.data, partial=True, context={"library": library}
        )
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            profile = serializer.save()
            cancelled = (0, 0)
            if profile.local_only and not was_local:
                cancelled = services.cancel_local_only(profile_items(profile))
            record(
                Action.LOAN_PROFILE_UPDATED,
                request=request._request,
                library=library,
                target=profile,
                requests_cancelled=cancelled[0],
                lines_cancelled=cancelled[1],
                **serializer.validated_data,
            )
        return Response(LoanProfileSerializer(profiles_qs(library).get(pk=profile.pk)).data)

    def delete(self, request: Request, profile_id: int) -> Response:
        """Deactivated, never erased (old audit events point to it); its books and magazine
        titles go back to the general rule."""
        library = self.get_library()
        if not self.can_edit(request, library):
            return Response(status=status.HTTP_403_FORBIDDEN)
        profile = self.get_profile(library, profile_id)
        with transaction.atomic():
            books = Book.objects.filter(rule_profile=profile).update(rule_profile=None)
            magazines = Magazine.objects.filter(rule_profile=profile).update(rule_profile=None)
            profile.is_active = False
            profile.save(update_fields=["is_active"])
            record(
                Action.LOAN_PROFILE_DELETED,
                request=request._request,
                library=library,
                target=profile,
                books=books,
                magazines=magazines,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- Staff (circulation desk) -----------------------------------------------------------------


class StaffMixin(LibraryScopedMixin):
    permission_classes = [IsAuthenticated, HasLibraryRole]
    allowed_roles = STAFF_ROLES


class CirculationOverview(StaffMixin, APIView):
    """Requests waiting for pickup and overdue loans: the counter's to-do list. The most
    urgent OVERVIEW_LIMIT of each, with the totals; the Empréstimos page lists them all."""

    OVERVIEW_LIMIT = 30

    def get(self, request: Request) -> Response:
        library = self.get_library()
        today = timezone.localdate()
        loans = loans_qs().filter(library=library)
        pickups = loans.filter(status=LoanStatus.REQUESTED, hold_until__gte=today).order_by(
            "hold_until", "requested_at"
        )
        overdue = loans.filter(status=LoanStatus.ACTIVE, due_date__lt=today).order_by("due_date")
        limit = self.OVERVIEW_LIMIT
        return Response(
            {
                "pickups": StaffLoanSerializer(pickups[:limit], many=True).data,
                "overdue": StaffLoanSerializer(overdue[:limit], many=True).data,
                "totals": {"pickups": pickups.count(), "overdue": overdue.count()},
            }
        )


def library_loans(library, params) -> tuple:
    """Open loans and requests of the Empréstimos page, filtered and searched as on screen,
    most urgent first, plus the count per filter. Shared by the page and its exports."""
    today = timezone.localdate()
    open_loans = loans_qs().filter(library=library).filter(open_loan_q())
    on_loan = Q(status=LoanStatus.ACTIVE)
    groups = {
        "all": Q(),
        "active": on_loan,
        "requested": Q(status=LoanStatus.REQUESTED),
        "soon": on_loan & Q(due_date__gte=today, due_date__lte=today + timedelta(days=2)),
        "overdue": on_loan & Q(due_date__lt=today),
    }
    # Every count in one pass over the open loans.
    counts = (
        Loan.objects.filter(library=library)
        .filter(open_loan_q())
        .aggregate(**{key: Count("id", filter=match) for key, match in groups.items()})
    )

    loans = open_loans.filter(groups.get(params.get("status", "all"), Q()))
    query = params.get("q", "").strip()
    if query:
        digits = "".join(c for c in query if c.isdigit())
        match = (
            Q(member__full_name__icontains=query)
            | Q(copy__book__title__icontains=query)
            | Q(copy__issue__magazine__title__icontains=query)
        )
        if digits:
            match |= Q(copy__registration_number=int(digits))
            if len(digits) >= 3:
                match |= Q(member__cpf__startswith=digits)
        loans = loans.filter(match)
    # Requests sort by their pickup deadline, loans by their due date.
    loans = loans.annotate(key_date=Coalesce("due_date", "hold_until")).order_by(
        "key_date", "member__full_name", "id"
    )
    return loans, counts


class LibraryLoans(StaffMixin, APIView):
    """Every open loan and request of the library, most urgent first, with filters."""

    def get(self, request: Request) -> Response:
        from apps.catalog.views import BookPagination

        library = self.get_library()
        loans, counts = library_loans(library, request.query_params)
        paginator = BookPagination()
        paginator.page_size = 50
        page = paginator.paginate_queryset(loans, request, view=self)
        if page:
            record(
                Action.PERSONAL_DATA_VIEWED,
                request=request._request,
                library=library,
                view="loans",
                user_ids=sorted({loan.member_id for loan in page}),
            )
        response = paginator.get_paginated_response(StaffLoanSerializer(page, many=True).data)
        response.data["counts"] = counts
        return response


class LibraryLoansExport(StaffMixin, APIView):
    """The Empréstimos page as ?kind=csv|pdf, with the filter and search shown on screen."""

    def get(self, request: Request) -> HttpResponse | Response:
        library = self.get_library()
        kind = request.query_params.get("kind", "csv")
        if kind not in ("csv", "pdf"):
            return Response(
                {"detail": _("Unknown export format.")}, status=status.HTTP_400_BAD_REQUEST
            )
        chosen = request.query_params.get("status", "all")
        if chosen not in exports.FILTERS:
            chosen = "all"
        # Only what the export prints: thousands of rows, without the page's extra joins.
        loans = list(
            library_loans(library, request.query_params)[0]
            .select_related(None)
            .values(*exports.EXPORT_VALUES)
        )
        language = request.user.language or None
        if kind == "csv":
            content = exports.loans_csv(loans, library, language)
            content_type = "text/csv; charset=utf-8"
        else:
            searched = bool(request.query_params.get("q", "").strip())
            content = exports.loans_pdf(loans, library, chosen, searched, language)
            content_type = "application/pdf"
        # The search text is not logged: it may hold part of a CPF.
        record(
            Action.REPORT_EXPORTED,
            request=request._request,
            library=library,
            report="loans",
            format=kind,
            filter=chosen,
            user_ids=sorted({loan["member_id"] for loan in loans}),
        )
        stamp = timezone.localdate().isoformat()
        response = HttpResponse(content, content_type=content_type)
        response["Content-Disposition"] = f'attachment; filename="emprestimos-{stamp}.{kind}"'
        return response


class CirculationMembers(StaffMixin, APIView):
    """Find a member of this library by name, CPF or card number."""

    def get(self, request: Request) -> Response:
        query = request.query_params.get("q", "").strip()
        digits = "".join(c for c in query if c.isdigit())
        if len(query) < 2:
            return Response([])
        library = self.get_library()
        # A card number (typed, or read by a barcode reader or the camera) finds one member.
        by_card = cards.find_member_by_card(library, query)
        if by_card:
            user = by_card.user
            return Response(
                [{"id": user.id, "full_name": user.full_name, "cpf": user.cpf, "card_match": True}]
            )
        members = LibraryMember.objects.filter(library=library, is_active=True).select_related(
            "user"
        )
        match = Q(user__full_name__icontains=query)
        if len(digits) >= 3:
            match |= Q(user__cpf__startswith=digits)
        members = members.filter(match).order_by("user__full_name")[:20]
        return Response(
            [{"id": m.user_id, "full_name": m.user.full_name, "cpf": m.user.cpf} for m in members]
        )


class CirculationMember(StaffMixin, APIView):
    """One member's open requests and loans at this library."""

    def get(self, request: Request, user_id: int) -> Response:
        library = self.get_library()
        membership = get_object_or_404(
            LibraryMember.objects.select_related("user"),
            library=library,
            user_id=user_id,
            is_active=True,
        )
        member = membership.user
        loans = loans_qs().filter(library=library, member=member).filter(open_loan_q())
        record(
            Action.PERSONAL_DATA_VIEWED,
            request=request._request,
            library=library,
            target=member,
            view="circulation",
        )
        rules = services.settings_for(library)
        member_blocks = MemberBlock.objects.filter(library=library, user=member).select_related(
            "created_by", "lifted_by"
        )
        active = member_blocks.filter(MemberBlock.active_q(timezone.localdate())).first()
        past = member_blocks.exclude(pk=active.pk) if active else member_blocks
        return Response(
            {
                "member": {
                    "id": member.id,
                    "full_name": member.full_name,
                    "cpf": member.cpf,
                    "is_minor": member.is_minor(),
                    "has_photo": bool(member.photo),
                },
                "card": {"number": cards.ensure_card(member, library).display_number},
                "loans": StaffLoanSerializer(loans.order_by("status", "due_date"), many=True).data,
                "max_active": rules.max_active,
                "has_overdue": services.overdue_loans(member, library).exists(),
                "fines": StaffFineSerializer(
                    unsettled_fines(member, library).select_related(*FINE_RELATED), many=True
                ).data,
                "block": MemberBlockSerializer(active).data if active else None,
                "past_blocks": MemberBlockSerializer(past[:5], many=True).data,
            }
        )


class CirculationCopy(StaffMixin, APIView):
    """Find a copy by registration number, with its open loan if any."""

    def get(self, request: Request, number: int) -> Response:
        library = self.get_library()
        copy = get_object_or_404(
            Copy.objects.select_related("book", "issue__magazine"),
            library=library,
            registration_number=number,
        )
        loan = loans_qs().filter(copy=copy).filter(open_loan_q()).first()
        if copy.book_id:
            title, detail = copy.book.title, copy.book.authors.replace(";", ",")
        else:
            title, detail = copy.issue.magazine.title, copy.issue.number
        return Response(
            {
                "id": copy.id,
                "registration_number": copy.registration_number,
                "title": title,
                "detail": detail,
                "kind": "book" if copy.book_id else "issue",
                "condition": copy.condition,
                "is_active": copy.is_active,
                "loan": StaffLoanSerializer(loan).data if loan else None,
            }
        )


class ItemQueue(StaffMixin, APIView):
    """The full waiting line of a book or an issue, in order (staff)."""

    kind = "book"

    def get(self, request: Request, item_id: int) -> Response:
        item = _book(self, item_id) if self.kind == "book" else _issue(self, item_id)
        line = (
            reservations_qs()
            .filter(status=ReservationStatus.WAITING, **{self.kind: item})
            .order_by("created_at", "id")
        )
        line = list(line)
        if line:
            record(
                Action.PERSONAL_DATA_VIEWED,
                request=request._request,
                library=self.get_library(),
                target=item,
                view="queue",
                user_ids=sorted({reservation.member_id for reservation in line}),
            )
        return Response(StaffReservationSerializer(line, many=True).data)


def copy_stats(field: str, ids) -> dict[int, dict]:
    """Copies of these books (field "book_id") or issues ("issue_id"), counted in two queries:
    {item id: {"total", "free", "on_loan", "awaiting_pickup", "unavailable", "next_due"}}."""
    from django.db.models import Count, Exists, OuterRef

    if not ids:
        return {}
    held = Loan.objects.filter(copy=OuterRef("pk")).filter(open_loan_q())
    copies = (
        Copy.objects.filter(**{f"{field}__in": ids, "is_active": True})
        .annotate(held=Exists(held))
        .values(field)
        .annotate(
            total=Count("id"),
            free=Count("id", filter=Q(condition=CopyCondition.GOOD, held=False)),
            unavailable=Count("id", filter=~Q(condition=CopyCondition.GOOD)),
        )
    )
    stats = {
        row[field]: {**row, "on_loan": 0, "awaiting_pickup": 0, "next_due": None} for row in copies
    }
    loans = (
        Loan.objects.filter(**{f"copy__{field}__in": ids, "copy__is_active": True})
        .filter(open_loan_q())
        .values(f"copy__{field}")
        .annotate(
            on_loan=Count("id", filter=Q(status=LoanStatus.ACTIVE)),
            awaiting_pickup=Count("id", filter=Q(status=LoanStatus.REQUESTED)),
            next_due=Min("due_date", filter=Q(status=LoanStatus.ACTIVE)),
        )
    )
    for row in loans:
        entry = stats.setdefault(row[f"copy__{field}"], {"total": 0, "free": 0, "unavailable": 0})
        entry.update(
            on_loan=row["on_loan"],
            awaiting_pickup=row["awaiting_pickup"],
            next_due=row["next_due"],
        )
    return stats


class QueuePagination(PageNumberPagination):
    page_size = 50


class LibraryQueues(StaffMixin, APIView):
    """Every book and magazine issue with people in line, longest wait first (staff),
    50 per page. A fixed number of queries whatever the number of lines."""

    def get(self, request: Request) -> Response:
        from django.db.models import Count

        library = self.get_library()
        waiting = Reservation.objects.filter(library=library, status=ReservationStatus.WAITING)
        query = request.query_params.get("q", "").strip()
        if query:
            waiting = waiting.filter(
                Q(book__title__icontains=query) | Q(issue__magazine__title__icontains=query)
            )
        lines = (
            waiting.values("book_id", "issue_id")
            .annotate(waiting=Count("id"), since=Min("created_at"))
            .order_by("since", "book_id", "issue_id")
        )
        paginator = QueuePagination()
        page = paginator.paginate_queryset(lines, request, view=self) or []
        book_ids = [line["book_id"] for line in page if line["book_id"]]
        issue_ids = [line["issue_id"] for line in page if line["issue_id"]]
        books = Book.objects.in_bulk(book_ids)
        issues = Issue.objects.select_related("magazine").in_bulk(issue_ids)
        stats = {
            "book": copy_stats("book_id", book_ids),
            "issue": copy_stats("issue_id", issue_ids),
        }
        empty = {"total": 0, "free": 0, "on_loan": 0, "awaiting_pickup": 0, "unavailable": 0}
        results = []
        for line in page:
            if line["book_id"]:
                numbers = stats["book"].get(line["book_id"], {})
            else:
                numbers = stats["issue"].get(line["issue_id"], {})
            numbers = {**empty, **numbers}
            results.append(
                {
                    "item": item_dict(books.get(line["book_id"]), issues.get(line["issue_id"])),
                    "waiting": line["waiting"],
                    "waiting_since": line["since"],
                    "copies": {key: numbers[key] for key in empty},
                    "next_due": numbers.get("next_due"),
                }
            )
        return paginator.get_paginated_response(results)


class StaffRemoveFromLine(StaffMixin, APIView):
    def post(self, request: Request, reservation_id: int) -> Response:
        library = self.get_library()
        reservation = get_object_or_404(Reservation, pk=reservation_id, library=library)
        try:
            services.cancel_reservation(reservation, ReservationEnd.STAFF)
        except RuleViolation as exc:
            return rule_error(exc)
        record(
            Action.RESERVATION_CANCELLED,
            request=request._request,
            library=library,
            target=reservation,
            by_staff=True,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class StaffLoanAction(StaffMixin, APIView):
    """pickup / return / cancel, chosen by the URL."""

    action = ""

    def post(self, request: Request, loan_id: int) -> Response:
        library = self.get_library()
        try:
            if self.action == "cancel":
                loan = get_object_or_404(Loan, pk=loan_id, library=library)
                services.cancel_request(loan)
                audit = Action.LOAN_CANCELLED
                extra = {"by_staff": True}
            else:
                serializer = CheckSerializer(data=request.data)
                serializer.is_valid(raise_exception=True)
                data = serializer.validated_data
                charge = data.pop("charge", None)
                if self.action == "pickup":
                    loan = services.confirm_pickup(loan_id, library, by=request.user, **data)
                    audit = Action.LOAN_PICKED_UP
                else:
                    loan = services.register_return(
                        loan_id, library, by=request.user, charge=charge, **data
                    )
                    audit = (
                        Action.LOAN_LOST if loan.status == LoanStatus.LOST else Action.LOAN_RETURNED
                    )
                extra = {"condition": data["condition"]}
        except Loan.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)
        except RuleViolation as exc:
            return rule_error(exc)
        record(audit, request=request._request, library=library, target=loan, **extra)
        loan = loans_qs().get(pk=loan.pk)
        fine = getattr(loan, "fine", None)
        if self.action == "return" and fine is not None:
            record(
                Action.FINE_CHARGED,
                request=request._request,
                library=library,
                target=fine,
                amount=str(fine.amount),
                reason=fine.reason,
            )
        return Response(StaffLoanSerializer(loan).data)


def months_ago(today, months: int):
    """The same day `months` months back (the last day of the month when it is shorter)."""
    import calendar

    month = today.month - months
    year = today.year + (month - 1) // 12
    month = (month - 1) % 12 + 1
    return today.replace(
        year=year, month=month, day=min(today.day, calendar.monthrange(year, month)[1])
    )


class LibraryMembers(StaffMixin, APIView):
    """Every member of the library with all-time totals and what needs attention, with
    filters, search and sorting (the staff Membros page)."""

    PERIODS = (3, 6, 12)
    SORTS = {
        "name": "user__full_name",
        "loans": "loans_total",
        "reservations": "reservations_total",
        "last_loan": "last_loan_at",
        "joined": "joined_at",
    }

    def get(self, request: Request) -> Response:
        from django.db.models import Exists, OuterRef, Subquery, Sum

        from apps.accounts.models import ADULT_AGE
        from apps.catalog.views import BookPagination
        from apps.fines.models import Fine, FineStatus

        library = self.get_library()
        today = timezone.localdate()
        params = request.query_params
        try:
            period = int(params.get("period", 3))
        except ValueError:
            period = 3
        if period not in self.PERIODS:
            period = 3
        since = months_ago(today, period)

        def per_member(queryset, value):
            return Subquery(
                queryset.filter(library=library, member=OuterRef("user"))
                .order_by()
                .values("member")
                .annotate(v=value)
                .values("v")[:1]
            )

        # Totals and the last pickup are kept on the membership (member_totals.py); what
        # needs attention now is computed for the page shown only.
        members = LibraryMember.objects.filter(library=library, is_active=True).select_related(
            "user"
        )
        attention = LibraryMember.objects.annotate(
            owed=per_member(
                Fine.objects.filter(status__in=[FineStatus.OPEN, FineStatus.PENDING]),
                Sum("amount"),
            ),
            is_late=Exists(
                Loan.objects.filter(
                    library=library,
                    member=OuterRef("user"),
                    status=LoanStatus.ACTIVE,
                    due_date__lt=today,
                )
            ),
            is_blocked=Exists(
                MemberBlock.objects.filter(library=library, user=OuterRef("user")).filter(
                    MemberBlock.active_q(today)
                )
            ),
        )
        adult_born_by = months_ago(today, ADULT_AGE * 12)
        # Filters and counts start from the loans, fines and blocks (few rows, indexed), never
        # from per-member subqueries over every member: those only fill the page shown.
        start = timezone.make_aware(datetime.combine(since, time.min))
        # Read as id lists first (a few thousand at most): as subqueries, PostgreSQL walked
        # the members in page order probing each one, seconds deep into the list.
        late = set(
            Loan.objects.filter(
                library=library, status=LoanStatus.ACTIVE, due_date__lt=today
            ).values_list("member_id", flat=True)
        )
        owing = set(
            Fine.objects.filter(
                library=library, status__in=[FineStatus.OPEN, FineStatus.PENDING], amount__gt=0
            ).values_list("member_id", flat=True)
        )
        blocked = set(
            MemberBlock.objects.filter(library=library)
            .filter(MemberBlock.active_q(today))
            .values_list("user_id", flat=True)
        )
        active = Q(last_loan_at__gte=start)
        groups = {
            "all": Q(),
            "active": active,
            "late": Q(user_id__in=late),
            "fines": Q(user_id__in=owing),
            "blocked": Q(user_id__in=blocked),
            "minor": Q(user__birth_date__gt=adult_born_by),
            "inactive": ~active | Q(last_loan_at__isnull=True),
        }
        # Every group counted in one pass over the members, kept for a minute (the tabs are
        # read on every page turn, sort and search; the rows themselves are always current).
        counts_key = f"members-tabs:{library.pk}:{today}:{since}"
        counts = cache.get(counts_key)
        if counts is None:
            counts = members.aggregate(
                **{key: Count("pk", filter=match) for key, match in groups.items()}
            )
            cache.set(counts_key, counts, COUNT_SECONDS)

        chosen = params.get("filter", "all")
        members = members.filter(groups.get(chosen, Q()))
        query = params.get("q", "").strip()
        if query:
            match = Q(user__full_name__icontains=query)
            digits = "".join(c for c in query if c.isdigit())
            if len(digits) >= 3:
                match |= Q(user__cpf__startswith=digits)
            by_card = cards.find_member_by_card(library, query)
            if by_card:
                match |= Q(pk=by_card.pk)
            members = members.filter(match)
        sort = params.get("sort", "name")
        field = self.SORTS.get(sort.lstrip("-"), "user__full_name")
        order = (
            F(field).desc(nulls_last=True)
            if sort.startswith("-")
            else F(field).asc(nulls_first=True)
        )
        members = members.order_by(order, "user__full_name", "id")

        paginator = BookPagination()
        paginator.page_size = 50
        page = paginator.paginate_queryset(members, request, view=self)
        page = fill_page(page, attention, ("owed", "is_late", "is_blocked"))
        rows = [
            {
                "id": m.user_id,
                "full_name": m.user.full_name,
                "cpf": m.user.cpf,
                "is_minor": m.user.is_minor(today),
                "is_late": m.is_late,
                "is_blocked": m.is_blocked,
                "owed": str(m.owed) if m.owed else None,
                "is_active": bool(
                    m.last_loan_at and timezone.localtime(m.last_loan_at).date() >= since
                ),
                "loans_total": m.loans_total,
                "reservations_total": m.reservations_total,
                "last_loan": timezone.localtime(m.last_loan_at).date() if m.last_loan_at else None,
                "joined_at": timezone.localtime(m.joined_at).date(),
            }
            for m in page
        ]
        if rows:
            record(
                Action.PERSONAL_DATA_VIEWED,
                request=request._request,
                library=library,
                screen="members",
                user_ids=[row["id"] for row in rows],
            )
        response = paginator.get_paginated_response(rows)
        response.data["counts"] = counts
        response.data["period"] = period
        return response
