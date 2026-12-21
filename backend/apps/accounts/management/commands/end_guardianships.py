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
        "Delete the guardian data of members who turned 18 (data minimization). "
        "Run daily in production."
    )

    def handle(self, *args, **options) -> None:
        cutoff = eighteenth_birthday_cutoff(timezone.localdate())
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
