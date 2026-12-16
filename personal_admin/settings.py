from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlsplit

from django.templatetags.static import static
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env", override=False)


def env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name, default)
    if value is None:
        return None
    value = value.strip()
    return value or None


def required_env(name: str) -> str:
    value = env(name)
    if value is None:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def resolve_path(raw_path: str | Path) -> Path:
    path = Path(raw_path).expanduser()
    if not path.is_absolute():
        path = BASE_DIR / path
    return path


BASE_URL = required_env("BASE_URL").rstrip("/")
BASE_HOST = urlsplit(BASE_URL).hostname or "localhost"
ADMIN_HOST = env("ADMIN_HOST", f"admin.{BASE_HOST}") or f"admin.{BASE_HOST}"

SECRET_KEY = required_env("SECRET_KEY")
DEBUG = env("DJANGO_DEBUG") == "1"

extra_allowed_hosts = {
    host.strip()
    for host in (env("ALLOWED_HOSTS_EXTRA", "") or "").split(",")
    if host.strip()
}
# Apps that the admin login also opens.
SSO_HOSTS = {
    host.strip() for host in (env("SSO_HOSTS", "") or "").split(",") if host.strip()
}
ALLOWED_HOSTS = sorted(
    {"127.0.0.1", "localhost", BASE_HOST, ADMIN_HOST, *extra_allowed_hosts, *SSO_HOSTS}
)

CSRF_TRUSTED_ORIGINS = sorted(
    {
        "http://127.0.0.1",
        "http://localhost",
        f"https://{BASE_HOST}",
        f"https://{ADMIN_HOST}",
    }
)

INSTALLED_APPS = [
    # Each one replaces templates of the ones after it.
    "dashboard",
    "unfold",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "redirects",
    "shared",
    "sso",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "personal_admin.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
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

WSGI_APPLICATION = "personal_admin.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": resolve_path(required_env("DATABASE_PATH")),
        "OPTIONS": {"timeout": 5},
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": (
            "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
        ),
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/admin/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
USE_X_FORWARDED_HOST = True
SESSION_COOKIE_SECURE = not DEBUG
# Counted from the last visit to the admin home page or an app's login.
SESSION_COOKIE_AGE = 30 * 24 * 60 * 60
CSRF_COOKIE_SECURE = not DEBUG

LOGIN_URL = "/admin/login/"
LOGIN_REDIRECT_URL = "/admin/"
LOGOUT_REDIRECT_URL = "/admin/login/"

ADMIN_TITLE = env("TITLE", "Personal Admin") or "Personal Admin"
BOOTSTRAP_ADMIN_USERNAME = env("DJANGO_ADMIN_USERNAME")
BOOTSTRAP_ADMIN_PASSWORD = env("DJANGO_ADMIN_PASSWORD")
BOOTSTRAP_ADMIN_EMAIL = env("DJANGO_ADMIN_EMAIL", "") or ""
# The admin home page links to every app this Caddyfile serves under BASE_HOST.
CADDYFILE = resolve_path(path) if (path := env("CADDYFILE")) else None
HIDDEN_WEB_APPS = {
    host.strip()
    for host in (env("HIDDEN_WEB_APPS", "") or "").split(",")
    if host.strip()
}
SESSIONS_DIR = resolve_path(path) if (path := env("SESSIONS_DIR")) else None
SLIDES_DIR = resolve_path(path) if (path := env("SLIDES_DIR")) else None
SYNCTHING_HOST = env("SYNCTHING_HOST")
SYNCTHING_CONFIG = resolve_path(env("SYNCTHING_CONFIG", "") or "")
ACTUAL_URL = env("ACTUAL_URL", "http://127.0.0.1:5006")
ACTUAL_ACCOUNT_DB = resolve_path(env("ACTUAL_ACCOUNT_DB", "") or "")
SITE_NAME = env("SITE_NAME", "Pujia") or "Pujia"

# The look of the admin: https://unfoldadmin.com/docs/configuration/settings/
UNFOLD = {
    "SITE_TITLE": ADMIN_TITLE,
    "SITE_HEADER": ADMIN_TITLE,
    "SITE_SYMBOL": "home",
    "SITE_FAVICONS": [
        {
            "rel": "icon",
            "type": "image/x-icon",
            "href": lambda request: static("dashboard/favicon.ico"),
        }
    ],
    "STYLES": [lambda request: static("dashboard/admin.css")],
    "LOGIN": {"form": "sso.forms.LimitedLoginForm"},
    "DASHBOARD_CALLBACK": "dashboard.menu.home_page",
    "GLOBAL_CALLBACK": "dashboard.menu.every_page",
    "SIDEBAR": {"navigation": "dashboard.menu.list_sections"},
    "COLORS": {
        "base": {
            "50": "oklch(98.5% 0 0)",
            "100": "oklch(96.7% .001 286.375)",
            "200": "oklch(92% .004 286.32)",
            "300": "oklch(87.1% .006 286.286)",
            "400": "oklch(70.5% .015 286.067)",
            "500": "oklch(55.2% .016 285.938)",
            "600": "oklch(44.2% .017 285.786)",
            "700": "oklch(37% .013 285.805)",
            "800": "oklch(27.4% .006 286.033)",
            "900": "oklch(21% .006 285.885)",
            "950": "oklch(14.1% .005 285.823)",
        },
        "primary": {
            "50": "oklch(97% .014 254.604)",
            "100": "oklch(93.2% .032 255.585)",
            "200": "oklch(88.2% .059 254.128)",
            "300": "oklch(80.9% .105 251.813)",
            "400": "oklch(70.7% .165 254.624)",
            "500": "oklch(62.3% .214 259.815)",
            "600": "oklch(54.6% .245 262.881)",
            "700": "oklch(48.8% .243 264.376)",
            "800": "oklch(42.4% .199 265.638)",
            "900": "oklch(37.9% .146 265.522)",
            "950": "oklch(28.2% .091 267.935)",
        },
    },
}
