from __future__ import annotations

import html
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote, urljoin

# A top-level Caddyfile block: hostnames, then everything up to the unindented brace.
SITE_BLOCK = re.compile(r"^([^\s#({][^\n]*?)\s*\{\n(.*?)^\}", re.MULTILINE | re.DOTALL)
# Directives that serve a real app, unlike blocks that only redirect or return an error.
SERVES_APP = re.compile(
    r"^\s*(reverse_proxy|file_server|import static_site)\b", re.MULTILINE
)
# Optional comments inside an app's block, like "# name: My App", "# section: Games",
# "# icon: home" (from fonts.google.com/icons), and "# open: /path" for its first page,
# which can also be a full address.
LABEL = re.compile(r"^\s*# (name|section|icon|open): *(.+?)\s*$", re.MULTILINE)
DEFAULT_SECTION = "Other web apps"
DEFAULT_ICON = "language"
TITLE = re.compile(r"<title>(.*?)</title>", re.DOTALL | re.IGNORECASE)


class WebApp(NamedTuple):
    name: str
    url: str
    icon: str


def list_web_apps(
    caddyfile: Path, domain: str, hidden: set[str]
) -> list[tuple[str, list[WebApp]]]:
    """Return each app under a domain, grouped by section.

    Sections and apps are sorted alphabetically, with the default section last.
    Apps without a name comment fall back to their subdomain.
    """
    try:
        config = caddyfile.read_text()
    except OSError:
        return []

    sections: dict[str, list[WebApp]] = {}
    for hosts, body in SITE_BLOCK.findall(config):
        if not SERVES_APP.search(body):
            continue
        labels = dict(LABEL.findall(body))
        for host in re.split(r"[,\s]+", hosts):
            if host.endswith(f".{domain}") and host not in hidden:
                name = labels.get("name", host.removesuffix(f".{domain}").capitalize())
                sections.setdefault(labels.get("section", DEFAULT_SECTION), []).append(
                    WebApp(
                        name=name,
                        url=urljoin(f"https://{host}", labels.get("open", "")),
                        icon=labels.get("icon", DEFAULT_ICON),
                    )
                )

    return [
        (section, sorted(sections[section], key=lambda app: app.name.casefold()))
        for section in sorted(
            sections, key=lambda name: (name == DEFAULT_SECTION, name.casefold())
        )
    ]


class PublishedPage(NamedTuple):
    name: str
    title: str
    url: str
    pdf_url: str | None
    updated: datetime


def list_published_pages(directory: Path, site_url: str) -> list[PublishedPage]:
    """Return every folder with its own index.html, the last updated first.

    A page's PDF is the file next to its folder with the same name.
    """
    pages: list[PublishedPage] = []
    for index in directory.glob("*/index.html"):
        name = index.parent.name
        found = TITLE.search(index.read_text(encoding="utf-8", errors="replace"))
        title = " ".join(html.unescape(found[1]).split()) if found else ""
        url = f"{site_url}/{quote(name)}"
        pages.append(
            PublishedPage(
                name=name,
                title=title or name,
                url=f"{url}/",
                pdf_url=f"{url}.pdf" if (directory / f"{name}.pdf").is_file() else None,
                updated=datetime.fromtimestamp(index.stat().st_mtime, UTC),
            )
        )
    return sorted(pages, key=lambda page: page.updated, reverse=True)
