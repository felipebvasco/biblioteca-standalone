"""Emails about membership requests of members aged 15-17.

Sent in the member's chosen language (else the deciding staff member's); guardians get pt-BR.
"""

from django.utils.translation import gettext_lazy as _

from apps.accounts.models import Guardian
from apps.core import mail

from .models import MembershipRequest


def send_membership_approved(request: MembershipRequest) -> None:
    library = request.library
    subject = _("Membership approved at %(library)s - Hub dos Livros")
    names = {"library": library.brand_name}
    context = {
        "member": request.user,
        "library": library.brand_name,
        "link": mail.app_link("/login"),
    }
    mail.send(
        request.user.email,
        subject,
        "libraries/emails/membership_approved.txt",
        context,
        language=request.user.language or None,
        subject_args=names,
        button=_("Log in"),
        library=library,
    )
    # The guardian is billed for fines, so they are told about the membership too.
    guardian = Guardian.objects.filter(minor=request.user).first()
    if guardian:
        mail.send(
            guardian.email,
            subject,
            "libraries/emails/membership_approved_guardian.txt",
            {**context, "guardian": guardian},
            language=mail.DEFAULT_LANGUAGE,
            subject_args=names,
            library=library,
        )


def send_membership_rejected(request: MembershipRequest) -> None:
    library = request.library
    mail.send(
        request.user.email,
        _("Membership request at %(library)s - Hub dos Livros"),
        "libraries/emails/membership_rejected.txt",
        {
            "member": request.user,
            "library": library.brand_name,
            "reason": request.rejection_reason,
            "link": mail.app_link("/login"),
        },
        language=request.user.language or None,
        subject_args={"library": library.brand_name},
        button=_("Open Hub dos Livros"),
        library=library,
    )
