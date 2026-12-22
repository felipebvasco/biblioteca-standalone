from django.conf import settings
from django.core import mail
from django.core.cache import cache

from apps.core import mail as app_mail


def test_reserved_invalid_domain_gets_no_email(db):
    """Test accounts (seed_mass uses @seed.invalid) never reach the SMTP server."""
    app_mail.send("someone@seed.invalid", "Olá", "emails/footer.txt", {"footer": {}})
    assert mail.outbox == []
    app_mail.send("someone@example.com", "Olá", "emails/footer.txt", {"footer": {}})
    assert len(mail.outbox) == 1


def test_cache_is_shared_by_every_process(db):
    """Login limits, dashboard numbers and counts live in the database, not per process."""
    assert settings.CACHES["default"]["BACKEND"].endswith("DatabaseCache")
    cache.set("probe", 42, 30)
    assert cache.get("probe") == 42
