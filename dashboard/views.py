from __future__ import annotations

from django.contrib import admin
from django.http import HttpRequest, HttpResponse

from sso.logic import give_pass


def admin_index(request: HttpRequest) -> HttpResponse:
    response = admin.site.index(request)
    give_pass(request, response)
    return response
