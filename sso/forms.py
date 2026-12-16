from __future__ import annotations

from ipaddress import IPv6Address, ip_address
from typing import Any

from django.core.cache import cache
from django.core.exceptions import ValidationError
from unfold.forms import AuthenticationForm

MAX_FAILURES = 10
WINDOW_SECONDS = 15 * 60


def failures_key(address: str) -> str:
    """Count an IPv6 home network as one visitor, since it owns a whole /64."""
    try:
        ip = ip_address(address)
    except ValueError:
        return "login-failures:unknown"
    if isinstance(ip, IPv6Address):
        return f"login-failures:{int(ip) >> 64:x}"
    return f"login-failures:{ip}"


class LimitedLoginForm(AuthenticationForm):
    """The admin login, closed for a while after too many wrong passwords."""

    def clean(self) -> dict[str, Any]:
        # The web server sets this header itself, so a visitor cannot forge it.
        key = failures_key(self.request.headers.get("X-Client-IP", ""))
        if cache.get(key, 0) >= MAX_FAILURES:
            raise ValidationError("Too many wrong passwords. Try again in 15 minutes.")
        try:
            cleaned = super().clean()
        except ValidationError:
            cache.add(key, 0, WINDOW_SECONDS)
            cache.incr(key)
            raise
        cache.delete(key)
        return cleaned
