"""Recompute every membership's totals (loans picked up, places taken in a line, last
pickup) from the loans and lines. The app keeps them up to date; run this after loading
data outside the app (an import, a restore of part of the data) if Membros looks wrong."""

from django.core.management.base import BaseCommand

from apps.libraries import member_totals


class Command(BaseCommand):
    help = "Recompute the loan and waiting-line totals shown on the Membros page."

    def handle(self, *args, **options) -> None:
        updated = member_totals.rebuild()
        self.stdout.write(f"{updated} memberships updated")
