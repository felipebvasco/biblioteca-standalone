from django.conf import settings

from apps.libraries.access import has_any_staff_access


class StaffSessionTimeoutMiddleware:
    """Staff sessions (worker and above, or platform admin) end after 30 idle minutes.

    Applies whenever the account holds any staff role, even while acting as a visitor,
    because staff can reach personal data. Each request pushes the deadline forward.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and has_any_staff_access(user):
            request.session.set_expiry(settings.STAFF_SESSION_IDLE_SECONDS)
        return self.get_response(request)
