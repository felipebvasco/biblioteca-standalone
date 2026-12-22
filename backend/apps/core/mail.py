"""Every email the platform sends: a plain-text template, plus an HTML version generated
from it in one branded layout (a line holding only a link becomes a button)."""

import re

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import translation
from django.utils.translation import gettext as _

LINK_ONLY = re.compile(r"https?://\S+")
DEFAULT_LANGUAGE = "pt-br"


def format_phone(digits: str) -> str:
    if len(digits) == 11:
        return f"({digits[:2]}) {digits[2:7]}-{digits[7:]}"
    if len(digits) == 10:
        return f"({digits[:2]}) {digits[2:6]}-{digits[6:]}"
    return digits


def app_link(path: str = "/") -> str:
    return settings.FRONTEND_URL.rstrip("/") + path


def _brand(library) -> dict | None:
    """The library's header for emails sent on its behalf: always its name, with its logo and
    color when set (the Hub's dark header and terracotta button otherwise)."""
    if library is None:
        return None
    from apps.libraries.branding import accent, logo_url

    color = accent(library)
    return {
        "name": library.brand_name,
        "color": color or "#2b2d42",
        "button": color or "#a94e3c",
        "logo": logo_url(library, absolute=True),
    }


def send(
    to: str,
    subject: str,
    template: str,
    context: dict,
    *,
    language: str | None = None,
    subject_args: dict | None = None,
    button: str = "",
    library=None,
    note: str = "",
) -> None:
    """Render `template` (text) in `language` and send it as text + HTML.

    Pass lazy strings (gettext_lazy) and `subject_args`, so they are translated in the
    recipient's language. `button` labels the link button; `library` (default: the
    installation's) adds its header and contact details; `note` is a small line under it
    (e.g. how to turn reminders off).
    """
    if to.lower().endswith(".invalid"):
        # The reserved .invalid domain never receives mail (RFC 2606): test data such as
        # seed_mass accounts. Skipped instead of failing at the SMTP server.
        return
    if library is None:
        # One library per installation: account emails (sign-up, password, invites) carry it
        # too. None only before the setup wizard creates it.
        from apps.libraries.models import Library

        library = Library.solo_or_none()
    with translation.override(language or translation.get_language() or DEFAULT_LANGUAGE):
        # Subjects end with the library's name (the software's before the setup).
        args = {
            "library": library.brand_name if library else "Hub dos Livros",
            **(subject_args or {}),
        }
        subject = str(subject)
        if "%(" in subject:
            subject = subject % args
        text = render_to_string(template, context).strip()
        blocks = [block.strip() for block in re.split(r"\n\s*\n", text) if block.strip()]
        parts = [
            {"link": block} if LINK_ONLY.fullmatch(block) else {"lines": block.splitlines()}
            for block in blocks
        ]
        footer = {
            "library": library.brand_name if library else "",
            "phone": format_phone(library.phone) if library and library.phone else "",
            "email": library.email if library else "",
            "note": str(note),
        }
        html = render_to_string(
            "emails/base.html",
            {
                "subject": subject,
                "parts": parts,
                "button": str(button) or _("Open Hub dos Livros"),
                "footer": footer,
                "brand": _brand(library),
            },
        )
        footer_text = render_to_string("emails/footer.txt", {"footer": footer}).strip()
    message = EmailMultiAlternatives(
        subject,
        f"{text}\n\n-- \n{footer_text}\n",
        settings.DEFAULT_FROM_EMAIL,
        [to],
    )
    message.attach_alternative(html, "text/html")
    message.send()
