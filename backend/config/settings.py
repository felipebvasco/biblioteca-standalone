"""Django settings for Hub dos Livros.

All environment-specific values come from environment variables (see .env.example).
Never hard-code secrets here.
"""

from datetime import timedelta
from pathlib import Path
from urllib.parse import unquote, urlsplit

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    DJANGO_ALLOWED_HOSTS=(list, []),
    DJANGO_CSRF_TRUSTED_ORIGINS=(list, []),
    DJANGO_SECURE_COOKIES=(bool, True),
    CNPJ_VALIDATE_CHECK_DIGITS=(bool, True),
)

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = env("DJANGO_CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "rest_framework",
    "axes",
    "apps.core",
    "apps.accounts",
    "apps.libraries",
    "apps.audit",
    "apps.legal",
    "apps.catalog",
    "apps.loans",
    "apps.fines",
    "apps.notifications",
    "apps.reports",
    "apps.privacy",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "apps.core.request_cache.RequestCacheMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.accounts.middleware.StaffSessionTimeoutMiddleware",
    "apps.legal.middleware.ConsentRequiredMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Must be last: turns django-axes lockouts into responses.
    "axes.middleware.AxesMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Database: PostgreSQL, configured through DATABASE_URL.
DATABASES = {"default": env.db("DATABASE_URL")}
# Keep each worker's database connection open between requests (seconds; 0 = close after
# every request). Health checks drop a connection the database closed.
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True

# One cache for every gunicorn process (in the database: no extra service): login limits per
# IP, the dashboard numbers and list counts, cover upload tokens. A per-process cache would
# multiply the limits by the number of processes and give each process its own numbers.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "app_cache",
        "OPTIONS": {"MAX_ENTRIES": 20_000, "CULL_FREQUENCY": 4},
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Authentication
AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = [
    # django-axes must come first so it can block locked-out CPFs.
    "axes.backends.AxesStandaloneBackend",
    "apps.accounts.backends.AccountBackend",
]
# Brute-force protection: 5 wrong passwords lock that CPF for 15 minutes.
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=15)
AXES_LOCKOUT_PARAMETERS = ["username"]
# authenticate() receives the CPF as "username" (also used by the admin login form).
AXES_USERNAME_FORM_FIELD = "username"
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_CALLABLE = "apps.accounts.lockout.lockout_response"
# Lockout is per CPF by design: locking by IP would block every member of a library
# sharing one network after a few typos. Per-IP limits come from DRF throttling instead.
SILENCED_SYSTEM_CHECKS = ["axes.W006"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Internationalization: Brazilian Portuguese by default, English available.
LANGUAGE_CODE = "pt-br"
LANGUAGES = [
    ("pt-br", "Português (Brasil)"),
    ("en", "English"),
]
LOCALE_PATHS = [BASE_DIR / "locale"]
USE_I18N = True
TIME_ZONE = "America/Sao_Paulo"
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
# Personal files (member photos): never served as static files, only through views that
# check who is asking (LGPD).
PRIVATE_MEDIA_ROOT = BASE_DIR / "private_media"

# Django REST Framework: session authentication (secure cookies + CSRF),
# and every endpoint requires login unless it explicitly opts out.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    # Views opt in to a limit by setting throttle_scope.
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.ScopedRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        # Per client IP. Raise it when many members log in from one shared address
        # (e.g. a school network behind one public IP).
        "auth_login": env("LOGIN_RATE_PER_IP", default="30/minute"),
        "auth_email": "10/hour",
        "cep": "60/minute",
        "isbn": "60/minute",
    },
}


# Email (Django 6.1 MAILERS), configured by one EMAIL_URL:
#   console://            print emails to the console (default)
#   smtp://host:1025      plain SMTP (Mailpit in local development, see compose.yaml)
#   smtp+tls://user:pass@host:587   SMTP with STARTTLS
#   smtps://user:pass@host:465      SMTP over SSL
def _mailer_from_url(url: str) -> dict:
    parsed = urlsplit(url)
    if parsed.scheme == "console":
        return {"BACKEND": "django.core.mail.backends.console.EmailBackend"}
    if parsed.scheme not in ("smtp", "smtp+tls", "smtps"):
        raise ValueError(f"Unsupported EMAIL_URL scheme: {parsed.scheme!r}")
    return {
        "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
        "OPTIONS": {
            "host": parsed.hostname,
            "port": parsed.port,
            "username": unquote(parsed.username) if parsed.username else None,
            "password": unquote(parsed.password) if parsed.password else None,
            "use_tls": parsed.scheme == "smtp+tls",
            "use_ssl": parsed.scheme == "smtps",
            "timeout": 10,
        },
    }


MAILERS = {"default": _mailer_from_url(env("EMAIL_URL", default="console://"))}
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="Hub dos Livros <no-reply@localhost>")

# Base URL of the frontend, used in links sent by email.
FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:5173")

# CNPJ format is always validated; check digits only when this is on.
CNPJ_VALIDATE_CHECK_DIGITS = env("CNPJ_VALIDATE_CHECK_DIGITS")

# Security
# Audit log retention (Marco Civil da Internet, Art. 15, requires at least 6 months).
AUDIT_RETENTION_DAYS = 365

# Optional: Google Books works without a key up to a daily limit.
GOOGLE_BOOKS_API_KEY = env("GOOGLE_BOOKS_API_KEY", default="")

SESSION_COOKIE_HTTPONLY = True
# Staff (worker and above) are logged out after this much inactivity.
STAFF_SESSION_IDLE_SECONDS = 30 * 60
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_FAILURE_VIEW = "apps.core.views.csrf_failure"
# Secure cookies require HTTPS; disable only for local development over HTTP.
SESSION_COOKIE_SECURE = env("DJANGO_SECURE_COOKIES")
CSRF_COOKIE_SECURE = env("DJANGO_SECURE_COOKIES")
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
