import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.libraries.models import LibraryMember

from .factories import give_role, make_library, make_member, make_person

pytestmark = pytest.mark.django_db


def client_for(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user)
    return client


def test_list_libraries_with_search_and_membership_flag() -> None:
    central = make_library()
    make_library(name="Biblioteca Rio", cnpj="11444777000161", city="Rio de Janeiro", state="RJ")
    make_library(name="Fechada", cnpj="12345678000195", is_active=False)
    person = make_person(1)
    make_member(person, central)
    client = client_for(person)

    everything = client.get(reverse("libraries")).json()
    assert [lib["name"] for lib in everything] == ["Biblioteca Central", "Biblioteca Rio"]
    assert everything[0]["is_member"] is True

    rio = client.get(reverse("libraries"), {"q": "rio"}).json()
    assert [lib["name"] for lib in rio] == ["Biblioteca Rio"]

    mine = client.get(reverse("libraries"), {"mine": "1"}).json()
    assert [lib["name"] for lib in mine] == ["Biblioteca Central"]


def test_join_is_immediate_and_shows_in_me() -> None:
    library = make_library()
    client = client_for(make_person(1))

    assert client.post(reverse("library-join", args=[library.pk])).status_code == 204
    me = client.get(reverse("auth-me")).json()
    assert me["memberships"] == [
        {
            "library_id": library.pk,
            "library_name": library.name,
            # No look of its own: the app keeps the Hub's.
            "branding": {
                "name": library.name,
                "primary_color": None,
                "palette": None,
                "logo_url": None,
            },
            "policy_pending": False,
        }
    ]


def test_join_twice_is_refused() -> None:
    library = make_library()
    person = make_person(1)
    make_member(person, library)
    response = client_for(person).post(reverse("library-join", args=[library.pk]))
    assert response.json()["code"] == "already_member"


def test_staff_only_account_must_complete_profile_to_join() -> None:
    library = make_library()
    response = client_for(make_person(1, complete=False)).post(
        reverse("library-join", args=[library.pk])
    )
    assert response.status_code == 400
    assert response.json()["code"] == "profile_incomplete"


def test_leave_and_rejoin() -> None:
    library = make_library()
    person = make_person(1)
    client = client_for(person)
    client.post(reverse("library-join", args=[library.pk]))

    assert client.post(reverse("library-leave", args=[library.pk])).status_code == 204
    membership = LibraryMember.objects.get(user=person)
    assert not membership.is_active and membership.left_at is not None

    assert client.post(reverse("library-join", args=[library.pk])).status_code == 204
    membership.refresh_from_db()
    assert membership.is_active and membership.left_at is None


def test_worker_can_also_be_member_of_own_library() -> None:
    library = make_library()
    person = make_person(1)
    give_role(person, library)
    assert client_for(person).post(reverse("library-join", args=[library.pk])).status_code == 204


def test_library_detail_only_for_members_and_staff() -> None:
    library = make_library()
    outsider = client_for(make_person(1))
    assert outsider.get(reverse("library-detail", args=[library.pk])).status_code == 404

    member = make_person(2)
    make_member(member, library)
    detail = client_for(member).get(reverse("library-detail", args=[library.pk]))
    assert detail.status_code == 200
    assert "cnpj" not in detail.json()
