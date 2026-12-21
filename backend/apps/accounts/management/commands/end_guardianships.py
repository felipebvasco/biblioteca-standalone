from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import ADULT_AGE, Guardian
from apps.audit.log import record
from apps.audit.models import Action


def eighteenth_birthday_cutoff(today):
    """People born on or before this date are adults today (29 Feb counts as 1 Mar)."""
    try:
        return today.replace(year=today.year - ADULT_AGE)
    except ValueError:  # today is 29 Feb
        return today.replace(year=today.year - ADULT_AGE, day=28)


class Command(BaseCommand):
    help = (
        "Start the membership of people who turned 18 while waiting for approval, and delete "
        "the guardian data of members who turned 18 (data minimization). Runs daily."
    )

    def handle(self, *args, **options) -> None:
        cutoff = eighteenth_birthday_cutoff(timezone.localdate())
        self.approve_new_adults(cutoff)
        # Guardians are kept while fines from the member's minority are unpaid.
        from apps.fines.models import Fine, FineStatus

        owing = Fine.objects.filter(
            billed_to_guardian=True, status__in=[FineStatus.OPEN, FineStatus.PENDING]
        ).values("member_id")
        guardians = (
            Guardian.objects.filter(minor__birth_date__lte=cutoff)
            .exclude(minor_id__in=owing)
            .select_related("minor")
        )
        count = 0
        for guardian in guardians:
            with transaction.atomic():
                record(Action.GUARDIAN_REMOVED, actor=None, target=guardian.minor)
                guardian.delete()
            count += 1
        self.stdout.write(f"Deleted the guardian data of {count} members who turned 18.")

    def approve_new_adults(self, cutoff) -> None:
        """A membership request still pending at 18 needs no approval any more."""
        from apps.libraries import services
        from apps.libraries.models import MembershipRequest, RequestStatus

        pending = MembershipRequest.objects.filter(
            status=RequestStatus.PENDING, user__birth_date__lte=cutoff, user__is_active=True
        ).select_related("user", "library")
        count = 0
        for request in pending:
            try:
                with transaction.atomic():
                    membership = services.join_library(request.user, request.library)
                    record(
                        Action.MEMBER_JOINED,
                        actor=None,
                        library=request.library,
                        target=membership,
                        turned_18=True,
                    )
            except services.RuleViolation:
                continue  # e.g. already a member: nothing to do
            count += 1
        self.stdout.write(f"Started the membership of {count} people who turned 18 while waiting.")
