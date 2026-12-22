from django.db import transaction
from django.db.models import CharField, Count, Exists, IntegerField, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils.translation import gettext as _
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.log import record
from apps.audit.models import Action
from apps.libraries.access import staff_role_in
from apps.libraries.views import LibraryScopedMixin

from . import covers, services
from .models import AgeRating, Copy, CopyCondition, Genre, Issue, Magazine
from .serializers import (
    CopyCreateSerializer,
    CopySerializer,
    IssueSerializer,
    IssueWriteSerializer,
    MagazineDetailSerializer,
    MagazineListSerializer,
    MagazineWriteSerializer,
)
from .views import (
    CatalogPagination,
    StaffMixin,
    count_copies,
    error,
    fill_page,
    free_copy_q,
    has_free_copy,
    loan_summary,
    local_only_impact,
    local_only_now,
    my_open_loans,
    my_reservations,
    queue_length,
    serve_line,
)

GOOD = CopyCondition.GOOD


def with_magazine_counts(queryset):
    issues = Issue.objects.filter(magazine=OuterRef("pk"), is_active=True)
    issues_count = issues.order_by().values("magazine").annotate(n=Count("id")).values("n")[:1]
    copies = Copy.objects.filter(
        issue__magazine=OuterRef("pk"), issue__is_active=True, is_active=True
    )
    newest_cover = (
        Issue.objects.filter(magazine=OuterRef("pk"), is_active=True)
        .exclude(cover="")
        .order_by("-year", "-month", "-id")
        .values("cover")[:1]
    )
    return queryset.annotate(
        issues_count=Coalesce(Subquery(issues_count, output_field=IntegerField()), 0),
        copies_total=count_copies(copies, "issue__magazine"),
        copies_available=count_copies(copies.filter(free_copy_q()), "issue__magazine"),
        latest_cover=Coalesce(Subquery(newest_cover), Value(""), output_field=CharField()),
    )


def with_issue_counts(queryset):
    # Ordered explicitly: Django drops Meta.ordering from GROUP BY queries, so the
    # annotation alone would return issues in no defined order instead of newest first.
    copies = Copy.objects.filter(issue=OuterRef("pk"), is_active=True)
    return queryset.order_by(*Issue._meta.ordering).annotate(
        copies_total=count_copies(copies, "issue"),
        copies_available=count_copies(copies.filter(free_copy_q()), "issue"),
    )


def ratings_up_to(age_max: str) -> list[str]:
    limit = AgeRating.minimum_age(age_max)
    return [c.value for c in AgeRating if AgeRating.minimum_age(c.value) <= limit]


class MagazineListCreate(LibraryScopedMixin, APIView):
    """Same rules as books: anyone logged in browses, staff register."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        library = self.get_library()
        is_staff = staff_role_in(request.user, library) is not None
        magazines = Magazine.objects.filter(library=library).prefetch_related("genres")
        if not (is_staff and request.query_params.get("inactive") == "1"):
            magazines = magazines.filter(is_active=True)
        params = request.query_params
        query = params.get("q", "").strip()
        if query:
            digits = "".join(c for c in query if c.isdigit() or c in "xX").upper()
            # Issues and genres through EXISTS: joins would repeat magazines (DISTINCT).
            headline = Issue.objects.filter(magazine=OuterRef("pk"), headline__icontains=query)
            genre = Genre.objects.filter(magazines=OuterRef("pk")).filter(
                Q(name_pt__icontains=query) | Q(name_en__icontains=query)
            )
            match = (
                Q(title__icontains=query)
                | Q(publisher__icontains=query)
                | Exists(headline)
                | Exists(genre)
            )
            if len(digits) >= 7:
                match |= Q(issn__contains=digits)
            magazines = magazines.filter(match)
        if params.get("genre", "").isdigit():
            magazines = magazines.filter(
                Exists(
                    Magazine.genres.through.objects.filter(
                        magazine=OuterRef("pk"), genre=params["genre"]
                    )
                )
            )
        if params.get("age_max") in {c.value for c in AgeRating}:
            magazines = magazines.filter(age_rating__in=ratings_up_to(params["age_max"]))
        if params.get("available") == "1":
            magazines = magazines.filter(has_free_copy(issue__magazine=OuterRef("pk"))).exclude(
                rule_profile__is_active=True, rule_profile__local_only=True
            )
        paginator = CatalogPagination()
        page = paginator.paginate_queryset(magazines.order_by("title", "id"), request, view=self)
        page = fill_page(
            page,
            with_magazine_counts(Magazine.objects.all()),
            ("issues_count", "copies_total", "copies_available", "latest_cover"),
        )
        data = MagazineListSerializer(page, many=True, context={"request": request}).data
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
        serializer = MagazineWriteSerializer(data=request.data, context={"library": library})
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        data.pop("is_active", None)
        magazine = services.create_magazine(library, created_by=request.user, **data)
        record(Action.MAGAZINE_CREATED, request=request._request, library=library, target=magazine)
        magazine = with_magazine_counts(Magazine.objects.filter(pk=magazine.pk)).get()
        return Response(
            MagazineDetailSerializer(magazine, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class MagazineDetail(LibraryScopedMixin, APIView):
    """The magazine with its issues, newest first."""

    permission_classes = [IsAuthenticated]

    def get_magazine(self, request: Request) -> Magazine:
        library = self.get_library()
        magazines = Magazine.objects.filter(library=library)
        if staff_role_in(request.user, library) is None:
            magazines = magazines.filter(is_active=True)
        return get_object_or_404(with_magazine_counts(magazines), pk=self.kwargs["magazine_id"])

    def payload(self, request: Request) -> dict:
        magazine = self.get_magazine(request)
        is_staff = staff_role_in(request.user, magazine.library) is not None
        issues = magazine.issues.all() if is_staff else magazine.issues.filter(is_active=True)
        data = MagazineDetailSerializer(magazine, context={"request": request}).data
        data["issues"] = IssueSerializer(with_issue_counts(issues), many=True).data
        mine = {
            loan["copy__issue_id"]: loan
            for loan in my_open_loans(request.user, copy__issue__magazine=magazine)
        }
        lines = my_reservations(request.user, issue__magazine=magazine)
        for issue in data["issues"]:
            issue["my_loan"] = loan_summary(mine.get(issue["id"]))
            issue["my_reservation"] = lines.get(issue["id"])
            if is_staff:
                issue["queue_length"] = queue_length({"issue_id": issue["id"]})
        if is_staff:
            data["local_only_impact"] = local_only_impact(list(issues.filter(is_active=True)))
        return data

    def get(self, request: Request, magazine_id: int) -> Response:
        return Response(self.payload(request))

    def patch(self, request: Request, magazine_id: int) -> Response:
        library = self.get_library()
        if staff_role_in(request.user, library) is None:
            return Response(status=status.HTTP_403_FORBIDDEN)
        magazine = self.get_magazine(request)
        was_active = magazine.is_active
        serializer = MagazineWriteSerializer(
            magazine, data=request.data, partial=True, context={"library": library}
        )
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        genres = data.pop("genres", None)
        became_local_only = local_only_now(magazine, data)
        with transaction.atomic():
            for field, value in data.items():
                setattr(magazine, field, value)
            magazine.save()
            if genres is not None:
                magazine.genres.set(genres)
            if became_local_only:
                from apps.loans.services import cancel_local_only

                cancel_local_only(list(magazine.issues.filter(is_active=True)))
        if was_active != magazine.is_active:
            action = (
                Action.MAGAZINE_REACTIVATED if magazine.is_active else Action.MAGAZINE_DEACTIVATED
            )
        else:
            action = Action.MAGAZINE_UPDATED
        fields = sorted([*data, *(["genres"] if genres is not None else [])])
        record(action, request=request._request, library=library, target=magazine, fields=fields)
        return Response(self.payload(request))


class MagazineStaffMixin(StaffMixin):
    def get_magazine(self) -> Magazine:
        return get_object_or_404(
            Magazine, pk=self.kwargs["magazine_id"], library=self.get_library()
        )

    def get_issue(self) -> Issue:
        return get_object_or_404(
            Issue, pk=self.kwargs["issue_id"], magazine__library=self.get_library()
        )


class IssueCreate(MagazineStaffMixin, APIView):
    def post(self, request: Request, magazine_id: int) -> Response:
        magazine = self.get_magazine()
        serializer = IssueWriteSerializer(data=request.data, context={"magazine": magazine})
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        data.pop("is_active", None)
        copy_data = {
            "acquisition": data.pop("acquisition"),
            "acquired_on": data.pop("acquired_on", None),
        }
        issue = services.create_issue(magazine, copy_data=copy_data, **data)
        record(
            Action.ISSUE_CREATED,
            request=request._request,
            library=magazine.library,
            target=issue,
            copies=data.get("copies", 0),
        )
        issue = with_issue_counts(Issue.objects.filter(pk=issue.pk)).get()
        return Response(IssueSerializer(issue).data, status=status.HTTP_201_CREATED)


class IssueDetail(MagazineStaffMixin, APIView):
    def patch(self, request: Request, issue_id: int) -> Response:
        issue = self.get_issue()
        serializer = IssueWriteSerializer(
            issue, data=request.data, partial=True, context={"magazine": issue.magazine}
        )
        serializer.is_valid(raise_exception=True)
        data = {
            k: v
            for k, v in serializer.validated_data.items()
            if k not in ("copies", "acquisition", "acquired_on")
        }
        for field, value in data.items():
            setattr(issue, field, value)
        issue.save()
        record(
            Action.ISSUE_UPDATED,
            request=request._request,
            library=issue.magazine.library,
            target=issue,
            fields=sorted(data),
        )
        issue = with_issue_counts(Issue.objects.filter(pk=issue.pk)).get()
        return Response(IssueSerializer(issue).data)


class IssueCover(MagazineStaffMixin, APIView):
    parser_classes = [MultiPartParser]

    def post(self, request: Request, issue_id: int) -> Response:
        issue = self.get_issue()
        upload = request.FILES.get("cover")
        if upload is None:
            return error("cover_required", _("Choose an image file."))
        try:
            jpeg = covers.to_jpeg(upload.read(covers.MAX_BYTES + 1))
        except covers.InvalidImage:
            return error("invalid_image", _("Use a JPEG, PNG or WebP image up to 5 MB."))
        old = issue.cover.name
        name = f"issue-{issue.pk}"
        issue.cover.save(f"{name}.jpg", covers.as_file(jpeg, name))
        if old and old != issue.cover.name:
            issue.cover.storage.delete(old)
        record(
            Action.ISSUE_UPDATED,
            request=request._request,
            library=issue.magazine.library,
            target=issue,
            fields=["cover"],
        )
        return Response({"cover_url": issue.cover.url})

    def delete(self, request: Request, issue_id: int) -> Response:
        issue = self.get_issue()
        if issue.cover:
            issue.cover.delete(save=True)
            record(
                Action.ISSUE_UPDATED,
                request=request._request,
                library=issue.magazine.library,
                target=issue,
                fields=["cover"],
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class IssueCopyListCreate(MagazineStaffMixin, APIView):
    def get(self, request: Request, issue_id: int) -> Response:
        copies = self.get_issue().copies.order_by("registration_number")
        return Response(CopySerializer(copies, many=True).data)

    def post(self, request: Request, issue_id: int) -> Response:
        issue = self.get_issue()
        serializer = CopyCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        copies = services.add_copies(issue, data.pop("count"), **data)
        record(
            Action.COPIES_ADDED,
            request=request._request,
            library=issue.magazine.library,
            target=issue,
            numbers=[c.registration_number for c in copies],
        )
        serve_line(issue)
        return Response(CopySerializer(copies, many=True).data, status=status.HTTP_201_CREATED)
