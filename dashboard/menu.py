from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import admin
from django.http import HttpRequest
from django.urls import reverse

from dashboard.logic import list_web_apps
from sso.logic import is_app_url

PERSONAL_SECTION = "Personal software"
# Admin apps that act like the other web apps.
# They are listed with them, open in their own tab, and have no side menu.
PERSONAL_ADMIN_APPS = ("redirects", "shared")
# Admin apps left out of the menu. Their pages still open by address.
HIDDEN_ADMIN_APPS = ("auth",)
MODEL_ICONS = {
    "RedirectRule": "alt_route",
    "SharedSession": "forum",
}


def app_link(url: str) -> str:
    """Open private apps through the login step, which renews the pass they need."""
    return f"/admin/go/?{urlencode({'to': url})}" if is_app_url(url) else url


def list_sections(request: HttpRequest) -> list[dict[str, Any]]:
    """Return the sections of links shared by the home page and the side menu."""
    web_apps = (
        list_web_apps(settings.CADDYFILE, settings.BASE_HOST, settings.HIDDEN_WEB_APPS)
        if settings.CADDYFILE
        else []
    )
    sections: dict[str, list[dict[str, Any]]] = {PERSONAL_SECTION: []}
    for section, apps in web_apps:
        sections[section] = [
            {
                "title": app.name,
                "link": app_link(app.url),
                "icon": app.icon,
                "new_tab": True,
            }
            for app in apps
        ]

    for app in admin.site.get_app_list(request):
        if app["app_label"] in HIDDEN_ADMIN_APPS:
            continue
        is_personal = app["app_label"] in PERSONAL_ADMIN_APPS
        section = PERSONAL_SECTION if is_personal else app["name"]
        sections.setdefault(section, []).extend(
            {
                "title": model["name"],
                "link": model["admin_url"],
                "add_link": model["add_url"],
                "icon": MODEL_ICONS.get(model["object_name"], "database"),
                "new_tab": is_personal,
            }
            for model in app["models"]
        )
    sections[PERSONAL_SECTION].sort(key=lambda item: str(item["title"]).casefold())

    return [
        {"title": name, "items": items} for name, items in sections.items() if items
    ]


def home_page(request: HttpRequest, context: dict[str, Any]) -> dict[str, Any]:
    return {**context, "sections": list_sections(request)}


def every_page(request: HttpRequest) -> dict[str, Any]:
    """Show the side menu only on the pages that are really about the admin."""
    home = reverse("admin:index")
    personal = tuple(
        reverse("admin:app_list", args=[app]) for app in PERSONAL_ADMIN_APPS
    )
    personal += (reverse("slides"),)
    return {
        "is_nav_sidebar_enabled": request.path != home
        and not request.path.startswith(personal)
    }
