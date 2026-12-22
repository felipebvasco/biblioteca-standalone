"""Write audit events. Call `record()` from views and services after an action succeeds."""

import json
import logging
from datetime import timedelta

from django.core.serializers.json import DjangoJSONEncoder
from django.db import models
from django.http import HttpRequest
from django.utils import timezone

from .models import Action, AuditEvent

logger = logging.getLogger(__name__)

REPEATED_VIEW_WINDOW = timedelta(minutes=1)


def client_ip(request: HttpRequest | None) -> str | None:
    # REMOTE_ADDR only: X-Forwarded-For is trivially spoofed. Behind a reverse proxy in
    # production, configure the proxy to set REMOTE_ADDR (or trust its header explicitly).
    if request is None:
        return None
    return request.META.get("REMOTE_ADDR") or None


def record(
    action: Action,
    *,
    request: HttpRequest | None = None,
    actor=None,
    library=None,
    target: models.Model | None = None,
    **metadata,
) -> AuditEvent | None:
    """Store an audit event. Never raises: a logging failure must not break the action."""
    if actor is None and request is not None:
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            actor = user
    target_type = target._meta.label_lower if target is not None else ""
    target_id = str(target.pk) if target is not None else ""
    try:
        # Money (Decimal), dates and the like become JSON text, so no event is lost to a type
        # the JSON column cannot store.
        metadata = json.loads(json.dumps(metadata, cls=DjangoJSONEncoder))
        if action == Action.PERSONAL_DATA_VIEWED:
            # The same list shown again within a minute (a page reloaded, the tab refocused)
            # tells nothing new: keep the first record. Two requests at the very same moment
            # (React's double run in development) may still both be recorded.
            repeated = AuditEvent.objects.filter(
                action=action,
                actor=actor,
                library=library,
                target_type=target_type,
                target_id=target_id,
                metadata=metadata,
                created_at__gte=timezone.now() - REPEATED_VIEW_WINDOW,
            ).first()
            if repeated is not None:
                return repeated
        return AuditEvent.objects.create(
            action=action,
            actor=actor,
            library=library,
            target_type=target_type,
            target_id=target_id,
            ip_address=client_ip(request),
            user_agent=(request.META.get("HTTP_USER_AGENT", "") if request else "")[:255],
            metadata=metadata,
        )
    except Exception:
        logger.exception("Could not write audit event %s", action)
        return None
