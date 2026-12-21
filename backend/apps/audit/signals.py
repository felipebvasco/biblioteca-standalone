from axes.signals import user_locked_out
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from apps.core.br import only_digits

from .log import record
from .models import Action


@receiver(user_logged_in)
def on_login(sender, request, user, **kwargs) -> None:
    record(Action.LOGIN, request=request, actor=user)


@receiver(user_logged_out)
def on_logout(sender, request, user, **kwargs) -> None:
    if user is not None:
        record(Action.LOGOUT, request=request, actor=user)


@receiver(user_login_failed)
def on_login_failed(sender, credentials, request=None, **kwargs) -> None:
    # The attempted CPF is kept to investigate attacks (security, legitimate interest).
    record(
        Action.LOGIN_FAILED,
        request=request,
        attempted_cpf=only_digits(credentials.get("username", "")),
    )


@receiver(user_locked_out)
def on_locked_out(sender, request, username, ip_address, **kwargs) -> None:
    record(Action.LOCKED_OUT, request=request, attempted_cpf=only_digits(username or ""))
