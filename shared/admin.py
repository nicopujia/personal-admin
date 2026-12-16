from __future__ import annotations

from typing import Any

from django.conf import settings
from django.contrib import admin
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse
from django.utils.html import format_html
from unfold.admin import ModelAdmin

from shared.logic import delete_files, mirror_files
from shared.models import SharedSession


@admin.register(SharedSession)
class SharedSessionAdmin(ModelAdmin):
    """The share command makes the pages, so here they can only be seen and deleted."""

    fields = ("title", "page", "updated_at")
    list_display = ("title", "page", "updated_at")
    list_filter = ("updated_at",)
    search_fields = ("title", "slug")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def changelist_view(
        self, request: HttpRequest, extra_context: dict[str, Any] | None = None
    ) -> HttpResponse:
        if settings.SESSIONS_DIR:
            mirror_files(settings.SESSIONS_DIR)
        return super().changelist_view(request, extra_context)

    def delete_model(self, request: HttpRequest, obj: SharedSession) -> None:
        delete_files(settings.SESSIONS_DIR, str(obj.slug))
        super().delete_model(request, obj)

    def delete_queryset(
        self, request: HttpRequest, queryset: QuerySet[SharedSession]
    ) -> None:
        for session in queryset:
            delete_files(settings.SESSIONS_DIR, str(session.slug))
        super().delete_queryset(request, queryset)

    @admin.display(description="Page")
    def page(self, obj: SharedSession) -> str:
        return format_html(
            '<a class="text-primary-600 dark:text-primary-500" href="https://sessions.{}/{}/"'
            ' target="_blank" rel="noopener">Open</a>',
            settings.BASE_HOST,
            obj.slug,
        )
