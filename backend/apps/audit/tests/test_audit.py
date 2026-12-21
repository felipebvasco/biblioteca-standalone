from datetime import timedelta
from io import StringIO

import pytest
from django.core import mail
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.tests.factories import CPF_1, PASSWORD, make_user, registration_payload
from apps.audit.log import record
from apps.audit.models import Action, AuditEvent
from apps.libraries.models import StaffRole
from apps.libraries.tests.factories import LIBRARY_PAYLOAD, give_role, make_library, make_person

pytestmark = pytest.mark.django_db


def actions() -> list[str]:
    return list(AuditEvent.objects.order_by("created_at", "id").values_list("action", flat=True))


def test_events_cannot_be_changed_or_deleted() -> None:
    event = record(Action.LOGIN)
    event.action = Action.LOGOUT
    with pytest.raises(RuntimeError):
        event.save()
    with pytest.raises(RuntimeError):
        event.delete()


def test_login_logout_and_failed_login_are_recorded() -> None:
    make_user()
    client = APIClient(REMOTE_ADDR="203.0.113.7", HTTP_USER_AGENT="pytest-browser")
    client.post(reverse("auth-login"), {"cpf": CPF_1, "password": "wrong"}, format="json")
    client.post(reverse("auth-login"), {"cpf": CPF_1, "password": PASSWORD}, format="json")
    client.post(reverse("auth-logout"))

    assert actions() == [Action.LOGIN_FAILED, Action.LOGIN, Action.LOGOUT]
    failed = AuditEvent.objects.get(action=Action.LOGIN_FAILED)
    assert failed.actor is None
    assert failed.metadata == {"attempted_cpf": CPF_1}
    assert failed.ip_address == "203.0.113.7"
    assert failed.user_agent == "pytest-browser"
    login = AuditEvent.objects.get(action=Action.LOGIN)
    assert login.actor.cpf == CPF_1


def test_lockout_is_recorded() -> None:
    make_user()
    client = APIClient()
    for _ in range(5):
        client.post(reverse("auth-login"), {"cpf": CPF_1, "password": "wrong"}, format="json")
    assert AuditEvent.objects.filter(action=Action.LOCKED_OUT).count() == 1


def test_registration_verification_and_password_reset_are_recorded() -> None:
    client = APIClient()
    client.post(reverse("auth-register"), registration_payload(), format="json")
    client.post(reverse("auth-password-reset"), {"email": "maria@example.com"}, format="json")

    assert Action.REGISTERED in actions()
    assert Action.PASSWORD_RESET_REQUESTED in actions()
    assert len(mail.outbox) == 2


def test_no_secrets_in_metadata() -> None:
    make_user()
    client = APIClient()
    client.post(reverse("auth-login"), {"cpf": CPF_1, "password": "S3cret!x"}, format="json")
    for event in AuditEvent.objects.all():
        assert "S3cret" not in str(event.metadata)


def test_library_and_staff_actions_are_recorded() -> None:
    admin = make_person(0, is_superuser=True, is_staff=True)
    client = APIClient()
    client.force_authenticate(admin)
    response = client.post(
        reverse("platform-libraries"),
        {**LIBRARY_PAYLOAD, "owner": {"cpf": make_person(1).cpf}},
        format="json",
    )
    library_id = response.json()["id"]
    client.patch(
        reverse("platform-library-detail", args=[library_id]), {"is_active": False}, format="json"
    )

    assert actions() == [Action.LIBRARY_CREATED, Action.STAFF_ADDED, Action.LIBRARY_SUSPENDED]
    created = AuditEvent.objects.get(action=Action.LIBRARY_CREATED)
    assert created.actor == admin
    assert created.library_id == library_id
    assert created.target_type == "libraries.library"


def test_staff_role_change_records_before_and_after() -> None:
    library = make_library()
    owner = make_person(0)
    give_role(owner, library, StaffRole.OWNER)
    staff = give_role(make_person(1), library, StaffRole.WORKER)
    client = APIClient()
    client.force_authenticate(owner)

    client.patch(
        reverse("library-staff-detail", args=[library.pk, staff.pk]),
        {"role": "manager"},
        format="json",
    )

    event = AuditEvent.objects.get(action=Action.STAFF_UPDATED)
    assert event.metadata == {"changes": {"role": ["worker", "manager"]}}
    assert event.library == library


def test_join_and_leave_are_recorded() -> None:
    library = make_library()
    client = APIClient()
    client.force_authenticate(make_person(1))
    client.post(reverse("library-join", args=[library.pk]))
    client.post(reverse("library-leave", args=[library.pk]))
    assert actions() == [Action.MEMBER_JOINED, Action.MEMBER_LEFT]


def test_prune_removes_only_events_older_than_retention(settings) -> None:
    settings.AUDIT_RETENTION_DAYS = 365
    old = record(Action.LOGIN)
    recent = record(Action.LOGIN)
    AuditEvent.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=366))
    AuditEvent.objects.filter(pk=recent.pk).update(created_at=timezone.now() - timedelta(days=364))

    out = StringIO()
    call_command("prune_audit_log", stdout=out)

    assert list(AuditEvent.objects.values_list("pk", flat=True)) == [recent.pk]
    assert "Deleted 1" in out.getvalue()


def test_record_never_breaks_the_action(monkeypatch) -> None:
    def boom(*args, **kwargs):
        raise RuntimeError("database down")

    monkeypatch.setattr(AuditEvent.objects, "create", boom)
    assert record(Action.LOGIN) is None
