from datetime import date
from io import BytesIO
from unittest import mock

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient

from apps.audit.models import Action, AuditEvent
from apps.catalog import covers, isbn, services
from apps.catalog.models import Book, Copy, CopyCondition, Genre
from apps.libraries.models import StaffRole
from apps.libraries.tests.factories import give_role, make_library, make_member, make_person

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


def png_bytes(size=(1200, 1800)) -> bytes:
    out = BytesIO()
    Image.new("RGB", size, (200, 100, 50)).save(out, format="PNG")
    return out.getvalue()


def book_payload(**extra) -> dict:
    data = {"title": "Dom Casmurro", "authors": "Machado de Assis", "age_rating": "L"}
    data.update(extra)
    return data


def create(client, library, **extra):
    return client.post(reverse("books", args=[library.pk]), book_payload(**extra), format="json")


def test_staff_creates_book_with_copies_numbered_per_library(library, worker) -> None:
    client = client_for(worker)
    romance = Genre.objects.get(name_pt="Romance", library=None)
    response = create(client, library, isbn="85-359-0277-5", genres=[romance.pk], copies=3)
    assert response.status_code == 201, response.data
    body = response.json()
    assert body["isbn"] == "9788535902778"
    assert body["copies_total"] == 3
    assert body["genres"][0]["name"] == "Romance"
    numbers = list(
        Copy.objects.filter(library=library).values_list("registration_number", flat=True)
    )
    assert numbers == [1, 2, 3]

    other = make_library(name="Outra", cnpj="11444777000161")
    book = Book.objects.create(library=other, title="X", age_rating="L")
    assert services.add_copies(book, 1)[0].registration_number == 1  # own counter, no gaps
    assert (
        services.add_copies(Book.objects.get(isbn="9788535902778"), 1)[0].registration_number == 4
    )
    assert AuditEvent.objects.filter(action=Action.BOOK_CREATED).count() == 1


def test_age_rating_required_and_isbn_validated(library, worker) -> None:
    client = client_for(worker)
    response = create(client, library, age_rating="", isbn="123")
    assert response.status_code == 400
    assert set(response.json()) >= {"age_rating", "isbn"}


def test_duplicate_isbn_in_same_library_refused(library, worker) -> None:
    client = client_for(worker)
    assert create(client, library, isbn="9788535902778").status_code == 201
    response = create(client, library, isbn="8535902775")
    assert response.status_code == 400
    assert "isbn" in response.json()


def test_other_library_genre_refused(library, worker) -> None:
    other = make_library(name="Outra", cnpj="11444777000161")
    foreign = Genre.objects.create(library=other, name_pt="Cordel", name_en="Cordel")
    response = create(client_for(worker), library, genres=[foreign.pk])
    assert response.status_code == 400


def test_members_and_visitors_browse_but_cannot_edit(library, worker) -> None:
    create(client_for(worker), library, copies=1)
    visitor = make_person(1)
    client = client_for(visitor)
    listing = client.get(reverse("books", args=[library.pk]))
    assert listing.status_code == 200
    assert listing.json()["count"] == 1
    assert listing.json()["library"] == {"id": library.pk, "name": library.name, "is_staff": False}
    assert create(client, library).status_code == 403
    book = Book.objects.get()
    assert client.get(reverse("book-copies", args=[library.pk, book.pk])).status_code == 403
    url = reverse("book-detail", args=[library.pk, book.pk])
    assert client.patch(url, {"title": "Y"}, format="json").status_code == 403


def test_search_and_filters(library, worker) -> None:
    client = client_for(worker)
    crime = Genre.objects.get(name_pt="Policial", library=None)
    create(
        client,
        library,
        title="O Caso dos Dez Negrinhos",
        authors="Agatha Christie",
        genres=[crime.pk],
        age_rating="12",
        copies=1,
    )
    create(
        client,
        library,
        title="It: A Coisa",
        authors="Stephen King",
        age_rating="18",
        isbn="9788581050393",
    )
    url = reverse("books", args=[library.pk])

    def titles(**params):
        return [b["title"] for b in client.get(url, params).json()["results"]]

    assert titles(q="agatha") == ["O Caso dos Dez Negrinhos"]
    assert titles(q="policial") == ["O Caso dos Dez Negrinhos"]
    assert titles(q="978-85-8105-039-3") == ["It: A Coisa"]
    assert titles(genre=crime.pk) == ["O Caso dos Dez Negrinhos"]
    assert titles(age_max="14") == ["O Caso dos Dez Negrinhos"]
    assert titles(available="1") == ["O Caso dos Dez Negrinhos"]


def test_minor_sees_restricted_books_marked(library, worker) -> None:
    create(client_for(worker), library, age_rating="18")
    minor = make_person(1, birth_date=date(timezone_year() - 15, 1, 1))
    make_member(minor, library)
    adult = make_person(2)
    url = reverse("books", args=[library.pk])
    assert client_for(minor).get(url).json()["results"][0]["age_restricted"] is True
    assert client_for(adult).get(url).json()["results"][0]["age_restricted"] is False


def timezone_year() -> int:
    from django.utils import timezone

    return timezone.localdate().year


def test_deactivated_books_hidden_from_members(library, worker) -> None:
    client = client_for(worker)
    book_id = create(client, library).json()["id"]
    url = reverse("book-detail", args=[library.pk, book_id])
    assert client.patch(url, {"is_active": False}, format="json").status_code == 200
    assert AuditEvent.objects.filter(action=Action.BOOK_DEACTIVATED).exists()
    visitor = client_for(make_person(1))
    assert visitor.get(url).status_code == 404
    assert visitor.get(reverse("books", args=[library.pk])).json()["count"] == 0
    listing = client.get(reverse("books", args=[library.pk]), {"inactive": "1"}).json()
    assert listing["count"] == 1


def test_copy_condition_changes_availability(library, worker) -> None:
    client = client_for(worker)
    book_id = create(client, library, copies=2).json()["id"]
    copy = Copy.objects.first()
    response = client.patch(
        reverse("copy-detail", args=[library.pk, copy.pk]), {"condition": "lost"}, format="json"
    )
    assert response.status_code == 200
    detail = client.get(reverse("book-detail", args=[library.pk, book_id])).json()
    assert detail["copies_total"] == 2
    assert detail["copies_available"] == 1
    event = AuditEvent.objects.get(action=Action.COPY_UPDATED)
    assert event.metadata["changes"] == {"condition": [CopyCondition.GOOD, "lost"]}

    added = client.post(
        reverse("book-copies", args=[library.pk, book_id]), {"count": 2}, format="json"
    )
    assert [c["registration_number"] for c in added.json()] == [3, 4]


def test_cover_upload_is_reencoded_and_resized(library, worker) -> None:
    client = client_for(worker)
    book_id = create(client, library).json()["id"]
    upload = SimpleUploadedFile("capa.png", png_bytes(), content_type="image/png")
    url = reverse("book-cover", args=[library.pk, book_id])
    response = client.post(url, {"cover": upload}, format="multipart")
    assert response.status_code == 200
    book = Book.objects.get()
    image = Image.open(book.cover.path)
    assert image.format == "JPEG"
    assert image.size[0] <= 600 and image.size[1] <= 900

    bad = SimpleUploadedFile("x.png", b"not an image", content_type="image/png")
    assert client.post(url, {"cover": bad}, format="multipart").status_code == 400
    assert client.delete(url).status_code == 204
    book.refresh_from_db()
    assert not book.cover


def test_lookup_endpoint_stashes_cover_and_suggests(library, worker, monkeypatch) -> None:
    monkeypatch.setattr(
        isbn,
        "SERVICES",
        [
            (
                "g",
                "Google Books",
                lambda code: {
                    "fields": {"title": "It", "cover_url": "https://books.example/it.jpg"},
                    "categories": ["Fiction / Horror"],
                    "mature": True,
                },
            )
        ],
    )
    monkeypatch.setattr(covers, "download", lambda url: covers.to_jpeg(png_bytes((300, 450))))
    client = client_for(worker)
    response = client.get(reverse("isbn-lookup", args=[library.pk, "9788581050393"]))
    body = response.json()
    assert body["found"] is True
    assert body["sources"] == {"title": "Google Books", "cover_url": "Google Books"}
    assert body["age_rating_hint"] == "18"
    horror = Genre.objects.get(name_pt="Terror", library=None)
    assert body["suggested_genre_ids"] == [horror.pk]
    assert "cover_url" not in body
    preview = client.get(reverse("stashed-cover", args=[library.pk, body["cover_token"]]))
    assert preview["Content-Type"] == "image/jpeg"

    created = create(client, library, title="It", cover_token=body["cover_token"])
    assert created.json()["cover_url"].startswith("/media/covers/")


def test_lookup_invalid_unavailable_and_staff_only(library, worker, monkeypatch) -> None:
    client = client_for(worker)
    assert client.get(reverse("isbn-lookup", args=[library.pk, "123"])).status_code == 400
    with mock.patch.object(isbn, "lookup", side_effect=isbn.LookupUnavailable):
        response = client.get(reverse("isbn-lookup", args=[library.pk, "9788535902778"]))
    assert response.status_code == 503
    visitor = client_for(make_person(1))
    url = reverse("isbn-lookup", args=[library.pk, "9788535902778"])
    assert visitor.get(url).status_code == 403


def test_cover_download_refuses_private_hosts() -> None:
    for url in ["http://books.example/x.jpg", "https://127.0.0.1/x.jpg", "https://localhost/x"]:
        with pytest.raises(covers.InvalidImage):
            covers.download(url)


def test_managers_add_genres_workers_cannot(library, worker) -> None:
    url = reverse("genres", args=[library.pk])
    payload = {"name_pt": "Cordel", "name_en": "Cordel"}
    assert client_for(worker).post(url, payload, format="json").status_code == 403
    manager = make_person(1)
    give_role(manager, library, StaffRole.MANAGER)
    client = client_for(manager)
    assert client.post(url, payload, format="json").status_code == 201
    assert client.post(url, {"name_pt": "cordel", "name_en": "x"}, format="json").status_code == 400
    assert (
        client.post(url, {"name_pt": "Policial", "name_en": "x"}, format="json").status_code == 400
    )
    names = [g["name"] for g in client.get(url).json()]
    assert "Cordel" in names and "Policial" in names and len(names) == 30
    other = make_library(name="Outra", cnpj="11444777000161")
    assert "Cordel" not in [
        g["name"] for g in client.get(reverse("genres", args=[other.pk])).json()
    ]
