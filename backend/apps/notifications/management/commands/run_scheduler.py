"""Runs the daily jobs at their times (the `scheduler` service in compose.yaml).

Every job is safe to run again, so jobs whose time already passed today run once when
the scheduler starts (catching up after downtime).
"""

import logging
import time
from datetime import datetime

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils import timezone

logger = logging.getLogger(__name__)

JOBS = [
    ("00:10", "expire_loan_requests"),
    ("03:00", "end_guardianships"),
    ("03:30", "anonymize_deleted_accounts"),
    ("04:00", "prune_audit_log"),
    ("08:00", "send_notices"),
]


class Command(BaseCommand):
    help = "Run the daily jobs (request expiry, emails, data clean-up) at their times."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--once", action="store_true", help="Run due jobs once and exit.")

    def handle(self, *args, once: bool = False, **options) -> None:
        last_run: dict[str, object] = {}
        self.stdout.write("Scheduler started: " + ", ".join(f"{t} {n}" for t, n in JOBS))
        while True:
            now = timezone.localtime()
            for at, name in JOBS:
                hour, minute = map(int, at.split(":"))
                due = now.time() >= datetime.min.replace(hour=hour, minute=minute).time()
                if due and last_run.get(name) != now.date():
                    last_run[name] = now.date()
                    close_old_connections()
                    try:
                        call_command(name, stdout=self.stdout)
                    except Exception:  # one failing job must not stop the others
                        logger.exception("Scheduled job %s failed", name)
            if once:
                return
            time.sleep(30)
