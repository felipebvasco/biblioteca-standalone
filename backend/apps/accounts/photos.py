"""Card photos: optional, added only by the person (with consent), removable by them at any
time and by library staff when unsuitable. Re-encoded like covers, which strips metadata
such as a phone photo's GPS location."""

from io import BytesIO

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from PIL import Image, ImageOps, UnidentifiedImageError

from apps.core import mail
from apps.libraries.services import RuleViolation

from .models import Guardian, User

MAX_BYTES = 5 * 1024 * 1024
MAX_SIZE = (480, 600)


def to_jpeg(raw: bytes) -> bytes:
    if len(raw) > MAX_BYTES:
        raise RuleViolation("invalid_image", str(_("Use a JPEG, PNG or WebP image up to 5 MB.")))
    try:
        image = Image.open(BytesIO(raw))
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise RuleViolation(
            "invalid_image", str(_("Use a JPEG, PNG or WebP image up to 5 MB."))
        ) from exc
    # Phones store photos sideways plus a rotation tag; apply it before the tag is dropped.
    image = ImageOps.exif_transpose(image).convert("RGB")
    image.thumbnail(MAX_SIZE)
    out = BytesIO()
    image.save(out, format="JPEG", quality=85, optimize=True)
    return out.getvalue()


@transaction.atomic
def set_photo(user: User, raw: bytes, *, consent: bool) -> None:
    if not consent:
        raise RuleViolation(
            "consent_required",
            str(_("Confirm that the photo may be used on your library cards.")),
            "consent",
        )
    jpeg = to_jpeg(raw)
    old = user.photo.name
    user.photo.save(f"user-{user.pk}.jpg", ContentFile(jpeg), save=False)
    user.photo_consent_at = timezone.now()
    user.save(update_fields=["photo", "photo_consent_at"])
    if old and old != user.photo.name:
        user.photo.storage.delete(old)
    if user.is_minor():
        transaction.on_commit(lambda: send_photo_added_to_guardian(user))


def remove_photo(user: User) -> bool:
    """Delete the photo and the consent. Returns False if there was none."""
    if not user.photo:
        return False
    user.photo.delete(save=False)
    user.photo_consent_at = None
    user.save(update_fields=["photo", "photo_consent_at"])
    return True


def send_photo_added_to_guardian(user: User) -> None:
    guardian = Guardian.objects.filter(minor=user).first()
    if guardian is None:
        return
    mail.send(
        guardian.email,
        _("A photo was added to %(member)s's library card - Hub dos Livros"),
        "accounts/emails/photo_added_guardian.txt",
        {
            "guardian": guardian,
            "member": user,
            "libraries": list(
                user.memberships.filter(is_active=True).values_list("library__name", flat=True)
            ),
        },
        language=mail.DEFAULT_LANGUAGE,
        subject_args={"member": user.full_name},
    )
