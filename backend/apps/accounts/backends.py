from django.contrib.auth.backends import ModelBackend


class AccountBackend(ModelBackend):
    """Django's backend, plus: an account waiting for deletion may log in (which cancels
    the deletion, see LoginView). Sessions still require an active account."""

    def user_can_authenticate(self, user) -> bool:
        return super().user_can_authenticate(user) or getattr(user, "deletion_pending", False)

    def get_user(self, user_id):
        user = super().get_user(user_id)
        return user if user is not None and user.is_active else None
