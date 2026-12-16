from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, cast

from django.db import transaction

from dashboard.logic import list_published_pages
from shared.models import SharedSession


@transaction.atomic
def mirror_files(directory: Path) -> None:
    """Make the rows match the pages that are really published."""
    objects = cast(Any, SharedSession).objects
    pages = list_published_pages(directory / "public", "")
    objects.exclude(slug__in=[page.name for page in pages]).delete()
    for page in pages:
        objects.update_or_create(
            slug=page.name, defaults={"title": page.title, "updated_at": page.updated}
        )


def delete_files(directory: Path, slug: str) -> None:
    """Take one page offline for good, with the note of how it was made."""
    page = directory / "public" / slug
    if page.parent != directory / "public" or slug in {"", ".", ".."}:
        raise ValueError(f"Not a page: {slug!r}")
    if page.exists():
        shutil.rmtree(page)
    (directory / "pages" / f"{slug}.json").unlink(missing_ok=True)
