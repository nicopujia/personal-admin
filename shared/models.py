from __future__ import annotations

from django.db import models


class SharedSession(models.Model):
    """A published conversation. Its files are the truth; this row mirrors them."""

    slug = models.CharField("address", max_length=255, primary_key=True)
    title = models.TextField()
    updated_at = models.DateTimeField("updated")

    class Meta:
        ordering = ["-updated_at", "slug"]
        verbose_name = "shared session"
        verbose_name_plural = "shared sessions"

    def __str__(self) -> str:
        return str(self.title)
