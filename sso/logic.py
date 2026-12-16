from __future__ import annotations

import hashlib
import secrets
import sqlite3
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlsplit
from xml.etree import ElementTree

from django.conf import settings
from django.contrib.auth import get_user
from django.contrib.sessions.backends.db import SessionStore
from django.contrib.sessions.models import Session
from django.http import HttpRequest, HttpResponse

from sso.models import AppPass

COOKIE = "__Secure-pujia_sso"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def pass_session_key(request: HttpRequest) -> str | None:
    """Return the admin session behind the request's pass, if that session is alive."""
    token = request.COOKIES.get(COOKIE)
    if not token:
        return None
    app_pass = cast(Any, AppPass).objects.filter(token_hash=hash_token(token)).first()
    if app_pass is None:
        return None

    # Django's own lookup also rejects expired sessions and changed passwords.
    session_request = HttpRequest()
    session_request.session = SessionStore(app_pass.session_key)
    user = cast(Any, get_user(session_request))
    return app_pass.session_key if user.is_active and user.is_superuser else None


def give_pass(request: HttpRequest, response: HttpResponse) -> None:
    """Set the pass cookie for the signed-in admin, and renew both expiry dates."""
    session_key = request.session.session_key
    token = request.COOKIES.get(COOKIE, "")
    if pass_session_key(request) != session_key:
        objects = cast(Any, AppPass).objects
        objects.exclude(
            session_key__in=cast(Any, Session).objects.values("session_key")
        ).delete()
        token = secrets.token_urlsafe(32)
        objects.create(token_hash=hash_token(token), session_key=session_key)

    request.session.modified = True
    response.set_cookie(
        COOKIE,
        token,
        max_age=settings.SESSION_COOKIE_AGE,
        domain=settings.BASE_HOST,
        secure=True,
        httponly=True,
        samesite="Lax",
    )


def is_foreign_request(request: HttpRequest, host: str) -> bool:
    """Tell whether another site, even a sibling subdomain, is driving the browser."""
    headers = request.headers
    if headers.get("Origin", f"https://{host}") != f"https://{host}":
        return True
    if headers.get("Sec-Fetch-Site", "none") in {"none", "same-origin"}:
        return False
    # Following a link from elsewhere is fine, embedding, fetching, or sending is not.
    return (
        headers.get("X-Forwarded-Method", request.method) not in {"GET", "HEAD"}
        or headers.get("Sec-Fetch-Mode") != "navigate"
        or headers.get("Sec-Fetch-Dest", "document") != "document"
    )


def is_app_url(url: str) -> bool:
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme == "https" and parts.netloc in settings.SSO_HOSTS


def syncthing_api_key(config: Path) -> str:
    return ElementTree.parse(config).findtext("gui/apikey") or ""


def actual_token(account_db: Path) -> str | None:
    """Return the token Actual Budget gives out after a correct password."""
    connection = sqlite3.connect(f"file:{account_db}?mode=ro", uri=True)
    try:
        row = connection.execute(
            "SELECT token FROM sessions WHERE auth_method = 'password'"
        ).fetchone()
    finally:
        connection.close()
    return row[0] if row else None
