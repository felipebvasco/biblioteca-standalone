from django.core.management.base import BaseCommand

from apps.notifications.notify import send_daily


class Command(BaseCommand):
    help = (
        "Send the daily emails: due in 2 days, due today, late (weekly) and fines unpaid "
        "for 4 and 8 weeks. Safe to run more than once a day."
    )

    def handle(self, *args, **options) -> None:
        counts = send_daily()
        summary = ", ".join(f"{kind}: {count}" for kind, count in counts.items())
        self.stdout.write(f"Emails sent - {summary}")
