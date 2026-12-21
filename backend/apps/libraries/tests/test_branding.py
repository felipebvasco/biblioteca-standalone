from io import BytesIO

import pytest
from django.core import mail as django_mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient

from apps.audit.models import Action, AuditEvent
from apps.audit.viewer import rows
from apps.core import mail
from apps.libraries import branding
from apps.libraries.cards import ensure_card
from apps.libraries.models import Library, StaffRole
from apps.libraries.tests.factories import give_role, make_library, make_member, make_person

pytestmark = pytest.mark.django_db

# The same values are pinned in frontend/src/utils/palette.test.ts: both sides must agree.
PALETTES = {
    # Too bright even at the last shade: shade 9 is darkened further (the loop path).
    "#FFFF00": (
        [
            "#FFFFEB",
            "#FFFFD1",
            "#FFFF9E",
            "#FFFF6B",
            "#FFFF38",
            "#FFFF1A",
            "#FFFF00",
            "#D1D100",
            "#A8A800",
            "#666600",
        ],
        9,
        4,
    ),
    "#2F5D8A": (
        [
            "#EEF2F6",
            "#DAE2EA",
            "#B0C1D3",
            "#86A1BB",
            "#5D81A4",
            "#446D96",
            "#2F5D8A",
            "#274C71",
            "#1F3D5B",
            "#182E45",
        ],
        6,
        3,
    ),
    "#F2D35B": (
        [
            "#FEFBF2",
            "#FDF7E1",
            "#FAEEC1",
            "#F7E5A0",
            "#F5DD7F",
            "#F3D76B",
            "#F2D35B",
            "#C6AD4B",
            "#A08B3C",
            "#796A2E",
        ],
        9,
        4,
    ),
}


@pytest.fixture(autouse=True)
def private_media(settings, tmp_path):
    settings.PRIVATE_MEDIA_ROOT = tmp_path


@pytest.fixture
def library():
    return make_library()


@pytest.fixture
def manager(library):
    person = make_person(1, full_name="Diego Gerente")
    give_role(person, library, StaffRole.MANAGER)
    return person


@pytest.fixture
def owner(library):
    person = make_person(0, full_name="Ana Dona")
    give_role(person, library, StaffRole.OWNER)
    return person


def client_for(user) -> APIClient:
    client = APIClient(HTTP_ACCEPT_LANGUAGE="pt-BR")
    client.force_authenticate(user)
    return client


def image(size=(800, 600), fmt="PNG", mode="RGBA", **save) -> bytes:
    out = BytesIO()
    Image.new(mode, size, (47, 93, 138, 255) if mode == "RGBA" else "#2F5D8A").save(
        out, format=fmt, **save
    )
    return out.getvalue()


def upload(client, library, raw: bytes, name="logo.png"):
    return client.post(
        reverse("library-branding-logo", args=[library.id]),
        {"logo": SimpleUploadedFile(name, raw)},
        format="multipart",
    )


# --- Palette ---------------------------------------------------------------------------------


@pytest.mark.parametrize("color", sorted(PALETTES))
def test_palette_matches_the_frontend(color) -> None:
    shades, light, dark = PALETTES[color]
    p = branding.palette(color)
    assert (p["shades"], p["light"], p["dark"]) == (shades, light, dark)
    assert p["adjusted"] is (light != 6)


@pytest.mark.parametrize(
    "color",
    [
        "#000000",
        "#FFFFFF",
        "#FFFF00",
        "#00FF00",
        "#E88873",
        "#8E5F5B",
        "#123456",
        "#7F7F7F",
        "#767676",
        "#E08A2E",
    ],
)
def test_every_color_gets_readable_shades(color) -> None:
    """No color is refused: the shades used always pass AA, in both modes."""
    p = branding.palette(color)
    light, dark = p["shades"][p["light"]], p["shades"][p["dark"]]
    assert branding.contrast(light, branding.WHITE) >= 4.5
    assert branding.contrast(light, branding.LIGHT_BACKGROUND) >= 4.5
    assert branding.contrast(dark, branding.DARK_SURFACE) >= 4.5
    assert branding.contrast(dark, branding.INK) >= 4.5
    # Bright enough that the app puts dark text on it.
    assert branding.luminance(dark) > branding.LUMINANCE_THRESHOLD


# --- Name and color --------------------------------------------------------------------------


def test_manager_saves_name_and_color_and_it_is_audited(library, manager) -> None:
    response = client_for(manager).put(
        reverse("library-branding", args=[library.id]),
        {"display_name": "  Central   de Campinas ", "primary_color": "#2f5d8a"},
        format="json",
    )
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Central de Campinas"
    assert body["primary_color"] == "#2F5D8A"
    assert body["palette"]["light"] == 6
    assert body["registered_name"] == "Biblioteca Central"
    library.refresh_from_db()
    assert library.brand_name == "Central de Campinas"

    event = AuditEvent.objects.get(action=Action.LIBRARY_BRANDING_UPDATED)
    assert event.actor == manager and event.library == library
    assert event.metadata["changes"] == {
        "display_name": [None, "Central de Campinas"],
        "primary_color": [None, "#2F5D8A"],
    }
    row = rows(list(AuditEvent.objects.filter(pk=event.pk)), library=library)[0]
    shown = " | ".join(f"{d['label']}: {d['value']}" for d in row["details"])
    assert "cor principal: — → #2F5D8A" in shown

    # Saving the same values again records nothing.
    client_for(manager).put(
        reverse("library-branding", args=[library.id]),
        {"display_name": "Central de Campinas", "primary_color": "#2F5D8A"},
        format="json",
    )
    assert AuditEvent.objects.filter(action=Action.LIBRARY_BRANDING_UPDATED).count() == 1


def test_reset_to_the_hub_look(library, owner) -> None:
    library.primary_color = "#2F5D8A"
    library.display_name = "Central"
    library.save()
    response = client_for(owner).put(
        reverse("library-branding", args=[library.id]),
        {"display_name": "Central", "primary_color": ""},
        format="json",
    )
    assert response.status_code == 200
    assert response.json()["palette"] is None
    assert response.json()["name"] == "Central"


@pytest.mark.parametrize("color", ["2F5D8A", "#2F5D8", "#GGGGGG", "red", "#2F5D8A00"])
def test_bad_colors_are_refused(library, manager, color) -> None:
    response = client_for(manager).put(
        reverse("library-branding", args=[library.id]),
        {"display_name": "", "primary_color": color},
        format="json",
    )
    assert response.status_code == 400
    assert "primary_color" in response.json()


def test_display_name_limit(library, manager) -> None:
    response = client_for(manager).put(
        reverse("library-branding", args=[library.id]),
        {"display_name": "x" * 61, "primary_color": ""},
        format="json",
    )
    assert response.status_code == 400


@pytest.mark.parametrize("role", [StaffRole.WORKER, None])
def test_only_owners_and_managers_edit(library, role) -> None:
    person = make_person(5)
    if role:
        give_role(person, library, role)
    else:
        make_member(person, library)
    client = client_for(person)
    url = reverse("library-branding", args=[library.id])
    assert client.get(url).status_code == 403
    assert (
        client.put(url, {"display_name": "X", "primary_color": ""}, format="json").status_code
        == 403
    )
    assert upload(client, library, image()).status_code == 403


def test_manager_of_another_library_cannot_edit(library) -> None:
    other = make_library("Outra", cnpj="11444777000161")
    person = make_person(2)
    give_role(person, other, StaffRole.MANAGER)
    response = client_for(person).put(
        reverse("library-branding", args=[library.id]),
        {"display_name": "Invadida", "primary_color": "#000000"},
        format="json",
    )
    assert response.status_code == 403
    library.refresh_from_db()
    assert library.display_name == ""


# --- Logo ------------------------------------------------------------------------------------


def test_logo_is_resized_reencoded_and_public(library, manager) -> None:
    response = upload(client_for(manager), library, image((2000, 1000)))
    assert response.status_code == 200
    url = response.json()["logo_url"]
    assert url == f"/api/libraries/{library.id}/logo/?v=1"

    public = APIClient().get(url)
    assert public.status_code == 200
    assert public["Content-Type"] == "image/png"
    assert "public" in public["Cache-Control"]
    stored = Image.open(BytesIO(b"".join(public.streaming_content)))
    assert stored.format == "PNG" and stored.size == (512, 256)
    assert stored.mode == "RGBA"  # transparency kept
    assert AuditEvent.objects.filter(action=Action.LIBRARY_LOGO_UPDATED).count() == 1


def test_logo_metadata_is_dropped(library, manager) -> None:
    exif = Image.Exif()
    exif[0x010F] = "CameraMaker"  # Make
    raw = image(fmt="JPEG", mode="RGB", exif=exif.tobytes())
    assert b"CameraMaker" in raw
    upload(client_for(manager), library, raw, "logo.jpg")
    library.refresh_from_db()
    with library.logo.open("rb") as f:
        assert b"CameraMaker" not in f.read()


def test_new_logo_replaces_the_old_file(library, manager, django_capture_on_commit_callbacks):
    client = client_for(manager)
    with django_capture_on_commit_callbacks(execute=True):
        upload(client, library, image())
    library.refresh_from_db()
    first = library.logo.name
    with django_capture_on_commit_callbacks(execute=True):
        response = upload(client, library, image((300, 300)))
    assert response.json()["logo_url"].endswith("?v=2")
    library.refresh_from_db()
    assert not library.logo.storage.exists(first)
    assert library.logo.storage.exists(library.logo.name)


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        (b'<svg xmlns="http://www.w3.org/2000/svg"></svg>', "logo_format"),
        (b"not an image", "logo_format"),
        (image(fmt="GIF", mode="RGB"), "logo_format"),
        (image((40, 300)), "logo_too_small"),
        (b"\x89PNG" + b"0" * (1024 * 1024), "logo_too_large"),
    ],
)
def test_bad_logos_are_refused(library, manager, raw, code) -> None:
    response = upload(client_for(manager), library, raw)
    assert response.status_code == 400
    assert response.json()["code"] == code
    library.refresh_from_db()
    assert not library.logo


def test_remove_logo(library, manager, django_capture_on_commit_callbacks) -> None:
    client = client_for(manager)
    upload(client, library, image())
    library.refresh_from_db()
    name = library.logo.name
    with django_capture_on_commit_callbacks(execute=True):
        response = client.delete(reverse("library-branding-logo", args=[library.id]))
    assert response.status_code == 200
    assert response.json()["logo_url"] is None
    library.refresh_from_db()
    assert not library.logo.storage.exists(name)
    assert APIClient().get(f"/api/libraries/{library.id}/logo/").status_code == 404
    assert AuditEvent.objects.filter(action=Action.LIBRARY_LOGO_REMOVED).count() == 1
    # Removing again changes nothing.
    client.delete(reverse("library-branding-logo", args=[library.id]))
    assert AuditEvent.objects.filter(action=Action.LIBRARY_LOGO_REMOVED).count() == 1


def test_suspended_library_logo_is_hidden(library, manager) -> None:
    upload(client_for(manager), library, image())
    Library.objects.filter(pk=library.pk).update(is_active=False)
    assert APIClient().get(f"/api/libraries/{library.id}/logo/").status_code == 404


# --- Where it shows --------------------------------------------------------------------------


def test_me_carries_each_librarys_branding(library, manager) -> None:
    library.primary_color = "#2F5D8A"
    library.display_name = "Central"
    library.save()
    member = make_person(3)
    make_member(member, library)
    me = client_for(member).get("/api/auth/me/").json()
    assert me["memberships"][0]["branding"]["name"] == "Central"
    assert me["memberships"][0]["branding"]["palette"]["shades"][6] == "#2F5D8A"
    staff = client_for(manager).get("/api/auth/me/").json()
    assert staff["staff_roles"][0]["branding"]["primary_color"] == "#2F5D8A"


def test_card_pdf_and_reports_use_the_branding(library, manager) -> None:
    upload(client_for(manager), library, image())
    library.refresh_from_db()
    library.primary_color = "#2F5D8A"
    library.display_name = "Central de Campinas"
    library.save()
    member = make_person(4)
    make_member(member, library)
    ensure_card(member, library)

    card = client_for(member).get(reverse("my-card-pdf", args=[library.id]))
    assert card.status_code == 200 and card.content.startswith(b"%PDF")
    cards = client_for(member).get(reverse("my-cards")).json()["cards"]
    assert cards[0]["library_name"] == "Central de Campinas"
    staff_me = client_for(manager).get("/api/auth/me/").json()
    # Pages show this name: the display name once set.
    assert staff_me["staff_roles"][0]["library_name"] == "Central de Campinas"
    assert cards[0]["branding"]["logo_url"].startswith(f"/api/libraries/{library.id}/logo/")

    report = client_for(manager).get(reverse("dashboard-export", args=[library.id]) + "?kind=pdf")
    assert report.status_code == 200 and report.content.startswith(b"%PDF")


def test_library_emails_use_its_header(library) -> None:
    library.primary_color = "#F2D35B"
    library.display_name = "Central"
    library.save()
    mail.send(
        "a@example.com", "Oi", "accounts/emails/photo_added_guardian.txt", {}, library=library
    )
    html = django_mail.outbox[-1].alternatives[0][0]
    # The shade that passes with white text, not the light yellow chosen.
    assert "background:#796A2E" in html
    assert ">Central</td>" in html
    assert "Central" in django_mail.outbox[-1].body

    plain = make_library("Sem cor", cnpj="11444777000161")
    mail.send("b@example.com", "Oi", "accounts/emails/photo_added_guardian.txt", {}, library=plain)
    html = django_mail.outbox[-1].alternatives[0][0]
    assert "background:#2b2d42" in html


def test_library_email_shows_the_logo(library, manager) -> None:
    upload(client_for(manager), library, image())
    library.refresh_from_db()
    mail.send(
        "a@example.com", "Oi", "accounts/emails/photo_added_guardian.txt", {}, library=library
    )
    html = django_mail.outbox[-1].alternatives[0][0]
    assert f"/api/libraries/{library.id}/logo/?v=1" in html
    assert "http" in html.split(f"/api/libraries/{library.id}/logo/")[0][-60:]


# --- Review follow-ups -----------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_saving_works_outside_a_test_transaction() -> None:
    """Like production: no transaction around the request (the row lock needs one)."""
    library = make_library()
    person = make_person(1)
    give_role(person, library, StaffRole.MANAGER)
    response = client_for(person).put(
        reverse("library-branding", args=[library.id]),
        {"display_name": "Central", "primary_color": "#2F5D8A"},
        format="json",
    )
    assert response.status_code == 200


def test_reset_keeps_the_name(library, owner) -> None:
    library.primary_color = "#2F5D8A"
    library.display_name = "Central"
    library.save()
    response = client_for(owner).put(
        reverse("library-branding", args=[library.id]), {"primary_color": ""}, format="json"
    )
    assert response.status_code == 200
    library.refresh_from_db()
    assert (library.primary_color, library.display_name) == ("", "Central")


def test_huge_dimensions_are_refused(library, manager) -> None:
    raw = image((5000, 100), mode="RGB")  # tiny file, too wide
    assert len(raw) < 1024 * 1024
    response = upload(client_for(manager), library, raw)
    assert response.json()["code"] == "logo_too_big"


def test_webp_and_exact_minimum_are_accepted(library, manager) -> None:
    assert upload(client_for(manager), library, image((64, 64), fmt="WEBP")).status_code == 200


def test_missing_upload_has_a_code(library, manager) -> None:
    response = client_for(manager).post(
        reverse("library-branding-logo", args=[library.id]), {}, format="multipart"
    )
    assert response.status_code == 400 and response.json()["code"] == "logo_required"


def test_rotation_is_applied_and_color_profile_dropped(library, manager) -> None:
    exif = Image.Exif()
    exif[0x0112] = 6  # Orientation: rotate 90 degrees
    out = BytesIO()
    Image.new("RGB", (300, 100), "#2F5D8A").save(
        out, format="JPEG", exif=exif.tobytes(), icc_profile=b"fake-icc-profile"
    )
    upload(client_for(manager), library, out.getvalue(), "logo.jpg")
    library.refresh_from_db()
    with library.logo.open("rb") as f:
        data = f.read()
    stored = Image.open(BytesIO(data))
    assert stored.size == (100, 300)
    assert "icc_profile" not in stored.info
    assert b"iCCP" not in data and b"eXIf" not in data


def test_logo_cache_depends_on_the_version(library, manager) -> None:
    upload(client_for(manager), library, image())
    current = APIClient().get(f"/api/libraries/{library.id}/logo/?v=1")
    assert "immutable" in current["Cache-Control"]
    old = APIClient().get(f"/api/libraries/{library.id}/logo/?v=0")
    assert "no-cache" in old["Cache-Control"]


def test_suspended_library_branding_is_not_editable(library, manager) -> None:
    Library.objects.filter(pk=library.pk).update(is_active=False)
    response = client_for(manager).get(reverse("library-branding", args=[library.id]))
    assert response.status_code in (403, 404)


def test_pdfs_survive_a_missing_logo_file_and_long_names(library, manager) -> None:
    from apps.libraries.card_render import fit

    upload(client_for(manager), library, image())
    library.refresh_from_db()
    library.display_name = "Biblioteca Municipal Professora Maria Aparecida de Souza Lim"
    library.save()
    assert len(library.display_name) <= 60
    member = make_person(4)
    make_member(member, library)
    ensure_card(member, library)
    assert client_for(member).get(reverse("my-card-pdf", args=[library.id])).status_code == 200

    library.logo.storage.delete(library.logo.name)
    assert client_for(member).get(reverse("my-card-pdf", args=[library.id])).status_code == 200
    report = client_for(manager).get(reverse("dashboard-export", args=[library.id]) + "?kind=pdf")
    assert report.status_code == 200
    loans_pdf = client_for(manager).get(
        reverse("library-loans-export", args=[library.id]) + "?kind=pdf"
    )
    assert loans_pdf.status_code == 200 and loans_pdf.content.startswith(b"%PDF")

    from reportlab.pdfbase.pdfmetrics import stringWidth

    cut = fit(library.display_name, 6, 150)
    assert cut.endswith("…") and stringWidth(cut, "Helvetica-Bold", 6) <= 150


def test_branding_events_are_in_the_settings_category() -> None:
    from apps.audit.viewer import category_of

    for action in (
        Action.LIBRARY_BRANDING_UPDATED,
        Action.LIBRARY_LOGO_UPDATED,
        Action.LIBRARY_LOGO_REMOVED,
    ):
        assert category_of(action) == "settings"
