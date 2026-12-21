from io import BytesIO

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.audit.models import Action, AuditEvent
from apps.libraries import cards
from apps.libraries.models import LibraryCard, MembershipRequest
from apps.libraries.services import approve_request, join_library
from apps.libraries.tests.factories import make_library, make_person
from apps.loans.tests.test_loans import client_for
from apps.notifications.tests.test_notices import minor_with_guardian, to

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def private_media(settings, tmp_path):
    settings.PRIVATE_MEDIA_ROOT = tmp_path


@pytest.fixture
def emails(monkeypatch):
    monkeypatch.setattr(
        "django.db.transaction.on_commit", lambda func, using=None, robust=False: func()
    )
    return mail.outbox


def image_file(size=(1200, 1600), fmt="PNG"):
    out = BytesIO()
    Image.new("RGB", size, "#8E5F5B").save(out, format=fmt)
    return SimpleUploadedFile("me.png", out.getvalue(), content_type="image/png")


def upload(user, consent=True, file=None):
    data = {"photo": file or image_file()}
    if consent:
        data["consent"] = "true"
    return client_for(user).post(reverse("my-photo"), data, format="multipart")


def search(worker, library, q):
    url = reverse("circulation-members", args=[library.pk])
    return client_for(worker).get(url, {"q": q}).json()


def test_joining_creates_a_card_and_the_member_sees_it(library):
    person = make_person(2)
    join_library(person, library)
    card = LibraryCard.objects.get(user=person, library=library)
    assert len(card.number) == 8 and card.number[0] != "0"

    data = client_for(person).get(reverse("my-cards")).json()
    [mine] = data["cards"]
    assert mine["number"] == card.display_number
    assert mine["library_name"] == library.name and mine["blocked"] is False
    assert data["photo_version"] is None

    qr = client_for(person).get(reverse("my-card-qr", args=[library.pk]))
    assert qr.status_code == 200 and qr["Content-Type"] == "image/svg+xml"
    pdf = client_for(person).get(reverse("my-card-pdf", args=[library.pk]))
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert card.number in pdf["Content-Disposition"]


def test_a_missing_card_is_created_on_first_use(library, member):
    assert not LibraryCard.objects.filter(user=member).exists()
    [mine] = client_for(member).get(reverse("my-cards")).json()["cards"]
    assert mine["number"] == cards.active_card(member, library).display_number


def test_cards_only_for_active_memberships(library, member):
    other = make_library("Biblioteca do Bairro", "11444777000161")
    response = client_for(member).get(reverse("my-card-qr", args=[other.pk]))
    assert response.status_code == 404


def test_minor_gets_the_card_when_approved(library, worker):
    minor = minor_with_guardian(make_library("Outra", "11444777000161"))
    request = MembershipRequest.objects.create(library=library, user=minor)
    assert cards.active_card(minor, library) is None
    approve_request(request, worker, guardian_authorized=True)
    assert cards.active_card(minor, library) is not None


def test_card_number_finds_the_member_at_the_desk(library, worker, member):
    card = cards.ensure_card(member, library)
    for typed in (card.number, card.display_number):
        [found] = search(worker, library, typed)
        assert found["id"] == member.id and found["card_match"] is True
    # Another library's staff can't find them by it.
    other = make_library("Biblioteca do Bairro", "11444777000161")
    from apps.libraries.tests.factories import give_role

    give_role(worker, other)
    assert search(worker, other, card.number) == []


def test_regenerating_stops_the_old_number(library, worker, member):
    old = cards.ensure_card(member, library)
    url = reverse("library-member-card-regenerate", args=[library.pk, member.pk])
    response = client_for(worker).post(url)
    assert response.status_code == 201
    new = cards.active_card(member, library)
    assert new.number != old.number and response.json()["number"] == new.display_number
    assert search(worker, library, old.number) == []
    assert search(worker, library, new.number)[0]["id"] == member.id
    event = AuditEvent.objects.get(action=Action.CARD_REGENERATED)
    assert event.metadata["old_number"] == old.number

    panel = client_for(worker).get(reverse("circulation-member", args=[library.pk, member.pk]))
    assert panel.json()["card"]["number"] == new.display_number


def test_regenerate_is_staff_only(library, member):
    url = reverse("library-member-card-regenerate", args=[library.pk, member.pk])
    assert client_for(member).post(url).status_code == 403


def test_photo_needs_consent_and_is_resized(library, worker, member):
    refused = upload(member, consent=False)
    assert refused.status_code == 400 and refused.json()["code"] == "consent_required"

    assert upload(member).status_code == 201
    member.refresh_from_db()
    assert member.photo_consent_at is not None
    with member.photo.open("rb") as f:
        stored = Image.open(f)
        assert stored.format == "JPEG" and stored.size[0] <= 480 and stored.size[1] <= 600
    assert AuditEvent.objects.filter(action=Action.PHOTO_ADDED, target_id=str(member.pk)).exists()

    mine = client_for(member).get(reverse("my-photo"))
    assert mine.status_code == 200 and mine["Content-Type"] == "image/jpeg"
    staff_url = reverse("library-member-photo", args=[library.pk, member.pk])
    assert client_for(worker).get(staff_url).status_code == 200
    panel = client_for(worker).get(reverse("circulation-member", args=[library.pk, member.pk]))
    assert panel.json()["member"]["has_photo"] is True


def test_photo_rejects_non_images(member):
    bad = SimpleUploadedFile("x.png", b"not an image", content_type="image/png")
    response = upload(member, file=bad)
    assert response.status_code == 400 and response.json()["code"] == "invalid_image"


def test_photo_is_private(library, member):
    upload(member)
    stranger = make_person(3)
    other = make_library("Biblioteca do Bairro", "11444777000161")
    from apps.libraries.tests.factories import give_role

    give_role(stranger, other)
    url = reverse("library-member-photo", args=[other.pk, member.pk])
    assert client_for(stranger).get(url).status_code == 404


def test_staff_and_member_can_remove_the_photo(library, worker, member):
    upload(member)
    url = reverse("library-member-photo", args=[library.pk, member.pk])
    assert client_for(worker).delete(url).status_code == 204
    member.refresh_from_db()
    assert not member.photo and member.photo_consent_at is None
    event = AuditEvent.objects.get(action=Action.PHOTO_REMOVED)
    assert event.metadata["by_staff"] is True

    upload(member)
    assert client_for(member).delete(reverse("my-photo")).status_code == 204
    member.refresh_from_db()
    assert not member.photo


def test_guardian_is_emailed_when_a_minor_adds_a_photo(library, emails):
    minor = minor_with_guardian(library)
    assert upload(minor).status_code == 201
    [message] = to("rosa@example.com")
    assert minor.full_name in message.subject
    assert library.name in message.body


def test_members_page_finds_a_card_number(library, worker, member):
    card = cards.ensure_card(member, library)
    url = reverse("library-members", args=[library.pk])
    rows = client_for(worker).get(url, {"q": card.display_number}).json()["results"]
    assert [row["id"] for row in rows] == [member.id]


def test_staff_see_and_print_a_members_card(library, worker, member):
    card = cards.ensure_card(member, library)
    data = client_for(worker).get(reverse("library-member-card", args=[library.pk, member.pk]))
    assert data.status_code == 200
    body = data.json()
    assert body["card"]["number"] == card.display_number and body["has_photo"] is False
    assert "cpf" not in body and "cpf" not in body["card"]
    assert AuditEvent.objects.filter(
        action=Action.PERSONAL_DATA_VIEWED, metadata__view="card"
    ).exists()

    qr = client_for(worker).get(reverse("library-member-card-qr", args=[library.pk, member.pk]))
    assert qr.status_code == 200 and qr["Content-Type"] == "image/svg+xml"
    pdf = client_for(worker).get(reverse("library-member-card-pdf", args=[library.pk, member.pk]))
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    # Members can't open other people's cards through the staff routes.
    other = make_person(3)
    from apps.libraries.tests.factories import make_member

    make_member(other, library)
    url = reverse("library-member-card", args=[library.pk, member.pk])
    assert client_for(other).get(url).status_code == 403
