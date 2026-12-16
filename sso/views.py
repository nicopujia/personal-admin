"""One login for every app.

The web server asks `verify` before it opens a private app.
It must never expose the `/sso/` paths to the public.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt

from sso.logic import (
    actual_token,
    give_pass,
    is_app_url,
    is_foreign_request,
    pass_session_key,
    syncthing_api_key,
)

ACTUAL_TIMEOUT_SECONDS = 10


@never_cache
def verify(request: HttpRequest) -> HttpResponse:
    """Answer 204 for the admin, a redirect to the login for a page, or an error."""
    host = request.get_host()
    if host not in settings.SSO_HOSTS or is_foreign_request(request, host):
        return HttpResponse(status=403)

    if pass_session_key(request):
        response = HttpResponse(status=204)
        if host == settings.SYNCTHING_HOST:
            response["X-API-Key"] = syncthing_api_key(settings.SYNCTHING_CONFIG)
        return response

    if request.headers.get("Sec-Fetch-Mode", "navigate") != "navigate":
        return HttpResponse(status=401)
    uri = request.headers.get("X-Forwarded-Uri", "/")
    query = urlencode({"to": f"https://{host}{uri}"})
    return redirect(f"{settings.BASE_URL}/admin/go/?{query}")


@never_cache
@staff_member_required
def go(request: HttpRequest) -> HttpResponse:
    """Give the signed-in admin a pass, then continue to the app they wanted."""
    target = request.GET.get("to", "")
    response = redirect(target if is_app_url(target) else "/admin/")
    give_pass(request, response)
    return response


def ask_actual(request: HttpRequest, path: str) -> HttpResponse:
    """Pass a request on to Actual Budget unchanged."""
    upstream = urllib.request.Request(
        f"{settings.ACTUAL_URL}{path}",
        data=request.body if request.method == "POST" else None,
        headers={
            "Content-Type": "application/json",
            "X-Forwarded-For": request.headers.get("X-Client-IP", ""),
        },
    )
    try:
        with urllib.request.urlopen(upstream, timeout=ACTUAL_TIMEOUT_SECONDS) as reply:
            status, body = reply.status, reply.read()
    except urllib.error.HTTPError as error:
        status, body = error.code, error.read()
    except OSError:
        return HttpResponse(status=502)
    return HttpResponse(body, status=status, content_type="application/json")


@never_cache
def actual_login_methods(request: HttpRequest) -> HttpResponse:
    """Tell Actual Budget's page to sign in by itself when the admin is signed in."""
    response = ask_actual(request, "/account/needs-bootstrap")
    if response.status_code != 200 or not pass_session_key(request):
        return response
    reply = json.loads(response.content)
    reply["data"]["loginMethod"] = "header"
    # Actual's page starts with the first active method, so this one goes first.
    reply["data"]["availableLoginMethods"].insert(
        0, {"method": "header", "active": 1, "displayName": "Admin login"}
    )
    return JsonResponse(reply)


@never_cache
@csrf_exempt
def actual_login(request: HttpRequest) -> HttpResponse:
    """Sign the admin in to Actual Budget, or let it check a typed password."""
    try:
        method = json.loads(request.body).get("loginMethod")
    except (ValueError, AttributeError):
        method = None
    if method != "header":
        return ask_actual(request, "/account/login")

    host = request.get_host()
    if request.method == "POST" and not is_foreign_request(request, host):
        token = pass_session_key(request) and actual_token(settings.ACTUAL_ACCOUNT_DB)
        if token:
            return JsonResponse({"status": "ok", "data": {"token": token}})
    return JsonResponse({"status": "error", "reason": "invalid-header"})
