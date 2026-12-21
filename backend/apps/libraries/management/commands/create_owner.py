"""Give a person the owner role from the server's command line.

For when nobody can log in as an owner any more (the only owner left, a lost email). Whoever
hosts the installation runs it; it is recorded in the audit log. It prints a one-time link to
set a password, so it works even while the email server is not set up.
"""

from django.contrib.auth.tokens import default_token_generator
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.emails import _frontend_link
from apps.accounts.models import User
from apps.audit.log import record
from apps.audit.models import Action
from apps.core.br import only_digits, validate_cpf
from apps.libraries import services
from apps.libraries.models import Library, LibraryStaff, StaffRole


class Command(BaseCommand):
    help = "Make a person an owner of the library (creating the account if needed)."

    def add_arguments(self, parser):
        parser.add_argument("--cpf", required=True)
        parser.add_argument("--name", default="", help="Full name (new accounts only).")
        parser.add_argument("--email", default="", help="Email (new accounts only).")

    def handle(self, *args, cpf: str, name: str, email: str, **options):
        library = Library.solo_or_none()
        if library is None:
            raise CommandError("The library has not been set up yet: finish the setup first.")
        cpf = only_digits(cpf)
        try:
            validate_cpf(cpf)
        except Exception as exc:
            raise CommandError(f"Invalid CPF: {cpf}") from exc

        with transaction.atomic():
            staff = LibraryStaff.objects.filter(library=library, user__cpf=cpf).first()
            if staff is not None:
                before = {"role": staff.role, "is_active": staff.is_active}
                staff.role = StaffRole.OWNER
                staff.is_active = True
                staff.save(update_fields=["role", "is_active", "updated_at"])
                changes = {
                    key: [before[key], value]
                    for key, value in (("role", staff.role), ("is_active", True))
                    if before[key] != value
                }
                if changes:
                    record(
                        Action.STAFF_UPDATED,
                        library=library,
                        target=staff,
                        changes=changes,
                        command_line=True,
                    )
            else:
                try:
                    staff = services.add_staff(
                        library,
                        cpf=cpf,
                        role=StaffRole.OWNER,
                        full_name=name.strip(),
                        email=email.strip().lower(),
                    )
                except services.RuleViolation as exc:
                    raise CommandError(exc.message) from exc
                record(
                    Action.STAFF_ADDED,
                    library=library,
                    target=staff,
                    role=staff.role,
                    command_line=True,
                )
        user: User = staff.user
        link = _frontend_link("/reset-password", user, default_token_generator.make_token(user))
        self.stdout.write(self.style.SUCCESS(f"{user.full_name} is now an owner."))
        self.stdout.write(f"Link to set a password (valid for a limited time):\n{link}")
