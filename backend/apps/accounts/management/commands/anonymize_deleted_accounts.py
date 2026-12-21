from django.core.management.base import BaseCommand

from apps.accounts import privacy
from apps.audit.log import record
from apps.audit.models import Action


class Command(BaseCommand):
    help = (
        "Anonymize the accounts whose deletion was asked more than the grace period ago "
        "(LGPD). Run daily."
    )

    def handle(self, *args, **options) -> None:
        count = 0
        for user in privacy.due_for_anonymization():
            privacy.anonymize(user)
            record(Action.ACCOUNT_ANONYMIZED, actor=None, target=user)
            count += 1
        self.stdout.write(f"Anonymized {count} deleted accounts.")
