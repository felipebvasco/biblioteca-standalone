from django.core.management.base import BaseCommand

from apps.loans.services import expire_requests


class Command(BaseCommand):
    help = "Mark loan requests not picked up in time as expired. Run daily."

    def handle(self, *args, **options):
        count = expire_requests()
        self.stdout.write(f"{count} request(s) expired.")
