"""Account emails. Sent in the person's chosen language, else the current request's."""

from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.utils.translation import gettext_lazy as _

from apps.core import mail

from .models import User
from .tokens import email_change_token, email_verification_token


def _frontend_link(path: str, user: User, token: str) -> str:
    query = urlencode({"uid": urlsafe_base64_encode(force_bytes(user.pk)), "token": token})
    return f"{settings.FRONTEND_URL.rstrip('/')}{path}?{query}"


def _send(user: User, subject, template: str, link: str, button) -> None:
    mail.send(
        user.email,
        subject,
        template,
        {"user": user, "link": link},
        language=user.language or None,
        button=button,
    )


def send_verification_email(user: User) -> None:
    link = _frontend_link("/verify-email", user, email_verification_token.make_token(user))
    _send(
        user,
        _("Confirm your email - Hub dos Livros"),
        "accounts/emails/verify_email.txt",
        link,
        _("Confirm my email"),
    )


def send_password_reset_email(user: User) -> None:
    link = _frontend_link("/reset-password", user, default_token_generator.make_token(user))
    _send(
        user,
        _("Reset your password - Hub dos Livros"),
        "accounts/emails/password_reset.txt",
        link,
        _("Choose a new password"),
    )


def send_staff_invitation_email(user: User, library_name: str, role: str) -> None:
    """New account created by a library owner or the platform admin: choose a password."""
    link = _frontend_link("/reset-password", user, default_token_generator.make_token(user))
    link += "&invite=1"
    mail.send(
        user.email,
        _("You have been invited to %(library)s - Hub dos Livros"),
        "accounts/emails/staff_invitation.txt",
        {"user": user, "link": link, "library": library_name, "role": role},
        language=user.language or None,
        subject_args={"library": library_name},
        button=_("Create my password"),
    )


def send_staff_added_email(user: User, library_name: str, role: str) -> None:
    """Existing account received a staff role."""
    mail.send(
        user.email,
        _("New role at %(library)s - Hub dos Livros"),
        "accounts/emails/staff_added.txt",
        {"user": user, "link": mail.app_link("/login"), "library": library_name, "role": role},
        language=user.language or None,
        subject_args={"library": library_name},
        button=_("Log in"),
    )


def send_email_change_confirmation(user: User) -> None:
    """To the new address: the change only happens when the person opens this link."""
    link = _frontend_link("/confirm-email", user, email_change_token.make_token(user))
    mail.send(
        user.pending_email,
        _("Confirm your new email - Hub dos Livros"),
        "accounts/emails/email_change.txt",
        {"user": user, "link": link, "new_email": user.pending_email},
        language=user.language or None,
        button=_("Confirm my new email"),
    )


def send_email_changed_notice(user: User, old_email: str) -> None:
    """To the old address, so a change the person didn't make doesn't go unnoticed."""
    mail.send(
        old_email,
        _("Your email was changed - Hub dos Livros"),
        "accounts/emails/email_changed.txt",
        {"user": user, "new_email": user.email},
        language=user.language or None,
    )


def send_deletion_scheduled(user: User, on) -> None:
    mail.send(
        user.email,
        _("Your account will be deleted - Hub dos Livros"),
        "accounts/emails/deletion_scheduled.txt",
        {"user": user, "date": on, "link": mail.app_link("/login")},
        language=user.language or None,
        button=_("Log in to cancel"),
    )


def send_deletion_cancelled(user: User) -> None:
    mail.send(
        user.email,
        _("Account deletion cancelled - Hub dos Livros"),
        "accounts/emails/deletion_cancelled.txt",
        {"user": user},
        language=user.language or None,
    )
