from django.urls import path

from . import views

urlpatterns = [
    path("csrf/", views.CsrfView.as_view(), name="auth-csrf"),
    path("register/", views.RegisterView.as_view(), name="auth-register"),
    path("verify-email/", views.VerifyEmailView.as_view(), name="auth-verify-email"),
    path(
        "resend-verification/",
        views.ResendVerificationView.as_view(),
        name="auth-resend-verification",
    ),
    path("login/", views.LoginView.as_view(), name="auth-login"),
    path("logout/", views.LogoutView.as_view(), name="auth-logout"),
    path("me/", views.MeView.as_view(), name="auth-me"),
    path("me/preferences/", views.PreferencesView.as_view(), name="auth-preferences"),
    path("me/email/", views.EmailChangeView.as_view(), name="auth-email-change"),
    path("me/export/", views.ExportView.as_view(), name="auth-export"),
    path("me/delete/", views.DeleteAccountView.as_view(), name="auth-delete-account"),
    path("confirm-email/", views.ConfirmEmailChangeView.as_view(), name="auth-confirm-email"),
    path("password-reset/", views.PasswordResetRequestView.as_view(), name="auth-password-reset"),
    path(
        "password-reset/confirm/",
        views.PasswordResetConfirmView.as_view(),
        name="auth-password-reset-confirm",
    ),
]
