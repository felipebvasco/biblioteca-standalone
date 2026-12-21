from datetime import date, timedelta
from io import StringIO

import pytest
from django.core import mail
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Guardian
from apps.audit.models import Action, AuditEvent
from apps.libraries.models import LibraryMember, MembershipRequest, RequestStatus, StaffRole

from .factories import give_role, make_library, make_member, make_person

pytestmark = pytest.mark.django_db


def client_for(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user)
    return client


def birth_for_age(years: int, days_after_birthday: int = 1) -> date:
    today = timezone.localdate()
    return today.replace(year=today.year - years) - timedelta(days=days_after_birthday)


def make_minor(n: int = 1, *, with_guardian: bool = True):
    minor = make_person(n, birth_date=birth_for_age(16))
    if with_guardian:
        Guardian.objects.create(
            minor=minor,
            full_name="Joana da Silva",
            cpf="15350946056",
            phone="11912345678",
            email="joana@example.com",
            relationship="mother",
        )
    return minor


@pytest.fixture
def library():
    return make_library()


@pytest.fixture
def worker(library):
    person = make_person(0)
    give_role(person, library, StaffRole.WORKER)
    return person


def request_join(user, library):
    return client_for(user).post(reverse("library-membership"))


def test_minor_join_creates_pending_request(library) -> None:
    minor = make_minor()
    response = request_join(minor, library)

    assert response.status_code == 202
    assert response.json()["status"] == "pending"
    assert not LibraryMember.objects.filter(user=minor).exists()
    assert MembershipRequest.objects.get(user=minor).status == RequestStatus.PENDING
    assert AuditEvent.objects.filter(action=Action.MEMBERSHIP_REQUESTED).exists()

    # Asking twice is refused; the membership status shows the pending state.
    assert request_join(minor, library).json()["code"] == "request_pending"
    status = client_for(minor).get(reverse("library-membership")).json()
    assert status == {"status": "pending", "rejection_reason": None}


def test_minor_without_guardian_cannot_request(library) -> None:
    response = request_join(make_minor(with_guardian=False), library)
    assert response.json()["code"] == "guardian_required"


def test_staff_sees_pending_requests_and_viewing_is_audited(library, worker) -> None:
    minor = make_minor()
    request_join(minor, library)

    me = client_for(worker).get(reverse("auth-me")).json()
    assert me["staff_role"]["pending_requests"] == 1

    data = client_for(worker).get(reverse("library-requests")).json()
    assert len(data) == 1
    assert data[0]["member"]["full_name"] == minor.full_name
    assert data[0]["member"]["age"] == 16
    assert data[0]["guardian"]["relationship_display"] == "Mãe"
    assert "cep" not in data[0]["member"]  # only what approval needs
    viewed = AuditEvent.objects.get(action=Action.PERSONAL_DATA_VIEWED)
    assert viewed.actor == worker
    assert viewed.metadata["user_ids"] == [minor.pk]


def test_approval_needs_in_person_guardian_confirmation(
    library, worker, django_capture_on_commit_callbacks
) -> None:
    minor = make_minor()
    request_join(minor, library)
    req = MembershipRequest.objects.get(user=minor)
    url = reverse("library-request-approve", args=[req.pk])

    refused = client_for(worker).post(url, {"guardian_authorized": False}, format="json")
    assert refused.status_code == 400
    assert "guardian_authorized" in refused.json()

    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        approved = client_for(worker).post(url, {"guardian_authorized": True}, format="json")
    assert approved.status_code == 204

    req.refresh_from_db()
    assert req.status == RequestStatus.APPROVED
    assert req.decided_by == worker
    assert req.guardian_authorized_in_person
    assert LibraryMember.objects.filter(user=minor, library=library, is_active=True).exists()
    assert sorted(m.to[0] for m in mail.outbox) == ["joana@example.com", minor.email]
    guardian_email = next(m for m in mail.outbox if m.to == ["joana@example.com"])
    assert guardian_email.subject.startswith("Entrada aprovada em Biblioteca Central")
    assert "Com a sua autorização" in guardian_email.body
    assert AuditEvent.objects.filter(action=Action.MEMBERSHIP_APPROVED, actor=worker).exists()

    # Already decided.
    again = client_for(worker).post(url, {"guardian_authorized": True}, format="json")
    assert again.json()["code"] == "request_decided"


def test_rejection_with_reason_and_new_request(
    library, worker, django_capture_on_commit_callbacks
) -> None:
    minor = make_minor()
    request_join(minor, library)
    req = MembershipRequest.objects.get(user=minor)
    url = reverse("library-request-reject", args=[req.pk])

    assert client_for(worker).post(url, {}, format="json").status_code == 400
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        response = client_for(worker).post(
            url, {"reason": "O responsável não compareceu."}, format="json"
        )
    assert response.status_code == 204
    assert [m.to[0] for m in mail.outbox] == [minor.email]
    assert "O responsável não compareceu." in mail.outbox[0].body

    status = client_for(minor).get(reverse("library-membership")).json()
    assert status == {"status": "rejected", "rejection_reason": "O responsável não compareceu."}

    # They can ask again later.
    assert request_join(minor, library).status_code == 202


def test_only_staff_can_decide(library) -> None:
    minor = make_minor()
    request_join(minor, library)
    req = MembershipRequest.objects.get(user=minor)
    outsider = make_person(2)  # a member, not staff
    make_member(outsider, library)

    for user in (outsider, minor):
        client = client_for(user)
        assert client.get(reverse("library-requests")).status_code == 403
        response = client.post(
            reverse("library-request-approve", args=[req.pk]),
            {"guardian_authorized": True},
            format="json",
        )
        assert response.status_code == 403


def test_turning_18_while_waiting_joins_directly(library) -> None:
    minor = make_minor()
    request_join(minor, library)
    minor.birth_date = birth_for_age(18)
    minor.save()

    assert request_join(minor, library).status_code == 204
    assert MembershipRequest.objects.get(user=minor).status == RequestStatus.CANCELLED


def test_daily_job_starts_the_membership_of_who_turned_18_while_waiting(library) -> None:
    waiting = make_minor(1)
    request_join(waiting, library)
    waiting.birth_date = birth_for_age(18, days_after_birthday=0)
    waiting.save()
    still_minor = make_minor(2)
    request_join(still_minor, library)

    out = StringIO()
    call_command("end_guardianships", stdout=out)

    assert LibraryMember.objects.filter(user=waiting, is_active=True).exists()
    assert MembershipRequest.objects.get(user=waiting).status == RequestStatus.CANCELLED
    assert not LibraryMember.objects.filter(user=still_minor).exists()
    event = AuditEvent.objects.get(action=Action.MEMBER_JOINED, metadata__turned_18=True)
    assert event.actor is None
    assert "Started the membership of 1 people" in out.getvalue()


def test_end_guardianships_deletes_guardian_data_at_18() -> None:
    adult_today = make_minor(1)
    adult_today.birth_date = birth_for_age(18, days_after_birthday=0)  # birthday is today
    adult_today.save()
    still_minor = make_minor(2)
    still_minor.birth_date = birth_for_age(18, days_after_birthday=-1)  # birthday tomorrow
    still_minor.save()

    out = StringIO()
    call_command("end_guardianships", stdout=out)

    assert not Guardian.objects.filter(minor=adult_today).exists()
    assert Guardian.objects.filter(minor=still_minor).exists()
    event = AuditEvent.objects.get(action=Action.GUARDIAN_REMOVED)
    assert event.target_id == str(adult_today.pk)
    assert "1 members" in out.getvalue()
