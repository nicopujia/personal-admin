from __future__ import annotations

from django.conf import settings
from django.contrib import admin
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render

from dashboard.logic import list_published_pages
from sso.logic import give_pass


def admin_index(request: HttpRequest) -> HttpResponse:
    response = admin.site.index(request)
    give_pass(request, response)
    return response


def slides(request: HttpRequest) -> HttpResponse:
    if not settings.SLIDES_DIR:
        raise Http404
    pages = list_published_pages(
        settings.SLIDES_DIR, f"https://slides.{settings.BASE_HOST}"
    )
    context = {**admin.site.each_context(request), "title": "Slides", "pages": pages}
    return render(request, "dashboard/slides.html", context)
