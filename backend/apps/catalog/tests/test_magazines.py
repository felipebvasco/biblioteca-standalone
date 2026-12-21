from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.audit.models import Action, AuditEvent
from apps.catalog import services
from apps.catalog.issn import InvalidIssn, normalize_issn
from apps.catalog.models import Book, Copy, Genre, Issue
from apps.libraries.models import StaffRole
from apps.libraries.tests.factories import give_role, make_library, make_member, make_person

from .test_catalog import png_bytes

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def library():
    return make_library()


@pytest.fixture
def worker(library):
    person = make_person(0)
    give_role(person, library, StaffRole.WORKER)
    return person


def client_for(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user)
    return client


def create_magazine(client, library, **extra):
    data = {"title": "Superinteressante", "publisher": "Abril", "age_rating": "L"}
    data.update(extra)
    return client.post(reverse("magazines", args=[library.pk]), data, format="json")


def create_issue(client, library, magazine_id, **extra):
    data = {"number": "482", "year": 2026, "month": 12}
    data.update(extra)
    url = reverse("magazine-issues", args=[library.pk, magazine_id])
    return client.post(url, data, format="json")


@pytest.mark.parametrize("value, expected", [("0034-7051", "00347051"), ("2049-3630", "20493630")])
def test_issn_valid(value, expected) -> None:
    assert normalize_issn(value) == expected


@pytest.mark.parametrize("value", ["", "1234-5678", "0034705", "abcd-efgh"])
def test_issn_invalid(value) -> None:
    with pytest.raises(InvalidIssn):
        normalize_issn(value)


def test_staff_registers_magazine_and_issues_sharing_the_tombo(library, worker) -> None:
    client = client_for(worker)
    science = Genre.objects.get(name_pt="Ciência", library=None)
    response = create_magazine(client, library, issn="0034-7051", genres=[science.pk])
    assert response.status_code == 201, response.data
    magazine_id = response.json()["id"]
    assert response.json()["issn"] == "0034-7051"

    book = Book.objects.create(library=library, title="Livro", age_rating="L")
    services.add_copies(book, 2)  # tombo 1 and 2
    issue = create_issue(client, library, magazine_id, copies=2)
    assert issue.status_code == 201, issue.data
    numbers = list(
        Copy.objects.filter(issue__isnull=False).values_list("registration_number", flat=True)
    )
    assert numbers == [3, 4]  # one sequence for books and magazines

    detail = client.get(reverse("magazine-detail", args=[library.pk, magazine_id])).json()
    assert detail["issues_count"] == 1
    assert detail["copies_available"] == 2
    assert detail["issues"][0]["number"] == "482"
    assert detail["genres"] == [{"id": science.pk, "name": "Ciência"}]
    assert AuditEvent.objects.filter(action=Action.MAGAZINE_CREATED).exists()
    assert AuditEvent.objects.filter(action=Action.ISSUE_CREATED).exists()


def test_issues_listed_newest_first(library, worker) -> None:
    # Created out of order: the page must not follow creation order.
    client = client_for(worker)
    magazine_id = create_magazine(client, library).json()["id"]
    created = {}
    for number, year, month in (
        ("101", 2026, 10),
        ("99", 2025, 12),
        ("102", 2026, 11),
        ("100", 2026, 1),
    ):
        response = create_issue(client, library, magazine_id, number=number, year=year, month=month)
        assert response.status_code == 201, response.data
        created[number] = response.json()["id"]
    hidden = reverse("issue-detail", args=[library.pk, created["100"]])
    assert client.patch(hidden, {"is_active": False}, format="json").status_code == 200

    url = reverse("magazine-detail", args=[library.pk, magazine_id])
    staff_view = client.get(url).json()["issues"]
    assert [i["number"] for i in staff_view] == ["102", "101", "100", "99"]
    visitor_view = client_for(make_person(1)).get(url).json()["issues"]
    assert [i["number"] for i in visitor_view] == ["102", "101", "99"]  # deactivated hidden


def test_validation(library, worker) -> None:
    client = client_for(worker)
    bad = create_magazine(client, library, issn="1234-5678", age_rating="")
    assert set(bad.json()) >= {"issn", "age_rating"}
    magazine_id = create_magazine(client, library, issn="00347051").json()["id"]
    assert "issn" in create_magazine(client, library, issn="0034-7051").json()
    assert create_issue(client, library, magazine_id).status_code == 201
    duplicate = create_issue(client, library, magazine_id, number=" 482 ")
    assert "number" in duplicate.json()
    assert "month" in create_issue(client, library, magazine_id, number="483", month=13).json()


def test_copy_belongs_to_book_or_issue(library) -> None:
    with pytest.raises(IntegrityError):
        Copy.objects.create(library=library, registration_number=1)


def test_list_search_filters_and_cover(library, worker) -> None:
    client = client_for(worker)
    tech = Genre.objects.get(name_pt="Tecnologia", library=None)
    first = create_magazine(client, library, genres=[tech.pk]).json()["id"]
    create_magazine(client, library, title="Placar", publisher="Globo", age_rating="12")
    older = create_issue(client, library, first, number="480", month=10, copies=1).json()
    newest = create_issue(client, library, first, number="482", month=12).json()
    for issue in (older, newest):
        url = reverse("issue-cover", args=[library.pk, issue["id"]])
        upload = SimpleUploadedFile("c.png", png_bytes((300, 450)), content_type="image/png")
        assert client.post(url, {"cover": upload}, format="multipart").status_code == 200

    url = reverse("magazines", args=[library.pk])

    def titles(**params):
        return [m["title"] for m in client.get(url, params).json()["results"]]

    assert titles() == ["Placar", "Superinteressante"]
    assert titles(q="abril") == ["Superinteressante"]
    assert titles(q="tecnologia") == ["Superinteressante"]
    assert titles(genre=tech.pk) == ["Superinteressante"]
    assert titles(age_max="10") == ["Superinteressante"]
    assert titles(available="1") == ["Superinteressante"]
    listing = client.get(url, {"q": "super"}).json()["results"][0]
    assert listing["cover_url"].endswith(f"issue-{newest['id']}.jpg")  # newest issue's cover
    assert listing["issues_count"] == 2


def test_visitors_browse_minors_flagged_staff_only_edit(library, worker) -> None:
    client = client_for(worker)
    magazine_id = create_magazine(client, library, age_rating="16").json()["id"]
    hidden = create_issue(client, library, magazine_id, number="1").json()
    create_issue(client, library, magazine_id, number="2")
    url = reverse("issue-detail", args=[library.pk, hidden["id"]])
    assert client.patch(url, {"is_active": False}, format="json").status_code == 200

    minor = make_person(1, birth_date=date(timezone.localdate().year - 15, 1, 1))
    make_member(minor, library)
    minor_client = client_for(minor)
    detail = minor_client.get(reverse("magazine-detail", args=[library.pk, magazine_id])).json()
    assert detail["age_restricted"] is True
    assert [i["number"] for i in detail["issues"]] == ["2"]  # deactivated issue hidden
    assert create_magazine(minor_client, library).status_code == 403
    assert create_issue(minor_client, library, magazine_id, number="3").status_code == 403
    copies_url = reverse("issue-copies", args=[library.pk, hidden["id"]])
    assert minor_client.get(copies_url).status_code == 403


def test_deactivate_magazine_and_add_issue_copies(library, worker) -> None:
    client = client_for(worker)
    magazine_id = create_magazine(client, library).json()["id"]
    issue_id = create_issue(client, library, magazine_id).json()["id"]
    added = client.post(
        reverse("issue-copies", args=[library.pk, issue_id]), {"count": 3}, format="json"
    )
    assert [c["registration_number"] for c in added.json()] == [1, 2, 3]
    assert Issue.objects.get().copies.count() == 3

    detail_url = reverse("magazine-detail", args=[library.pk, magazine_id])
    assert client.patch(detail_url, {"is_active": False}, format="json").status_code == 200
    assert AuditEvent.objects.filter(action=Action.MAGAZINE_DEACTIVATED).exists()
    visitor = client_for(make_person(1))
    assert visitor.get(detail_url).status_code == 404
    assert visitor.get(reverse("magazines", args=[library.pk])).json()["count"] == 0


def test_other_library_staff_cannot_touch_issues(library, worker) -> None:
    magazine_id = create_magazine(client_for(worker), library).json()["id"]
    issue_id = create_issue(client_for(worker), library, magazine_id).json()["id"]
    other = make_library(name="Outra", cnpj="11444777000161")
    outsider = make_person(1)
    give_role(outsider, other, StaffRole.OWNER)
    client = client_for(outsider)
    # Through their own library's URL, the issue does not exist.
    url = reverse("issue-detail", args=[other.pk, issue_id])
    assert client.patch(url, {"headline": "x"}, format="json").status_code == 404
    url = reverse("issue-detail", args=[library.pk, issue_id])
    assert client.patch(url, {"headline": "x"}, format="json").status_code == 403


def test_issue_label_prefixes_only_numbers() -> None:
    assert Issue(number="482").label == "nº 482"
    assert Issue(number="Edição especial").label == "Edição especial"
