from __future__ import annotations

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, cast

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase, override_settings

CADDYFILE = """\
(static_site) {
	file_server
}

example.com {
	reverse_proxy 127.0.0.1:1
}

# --- An app with nested blocks {
app.example.com {
	# name: My App
	# icon: rocket
	# open: /start
	handle /x {
		respond 204
	}
	import static_site /srv/app
}

z.example.com {
	# name: Zebra
	# open: https://example.com/admin/z/
	# section: Personal software
	reverse_proxy 127.0.0.1:5
}

unnamed.example.com {
	reverse_proxy 127.0.0.1:4
}

old.example.com {
	redir https://elsewhere.com{uri} 301
}

hidden.example.com {
	reverse_proxy 127.0.0.1:2
}

app.other.com {
	reverse_proxy 127.0.0.1:3
}
"""


REDIRECTS = "/admin/redirects/redirectrule/"


class AdminIndexTests(TestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        caddyfile = Path(directory.name) / "Caddyfile"
        caddyfile.write_text(CADDYFILE)
        overrides = override_settings(
            CADDYFILE=caddyfile,
            BASE_HOST="example.com",
            HIDDEN_WEB_APPS={"hidden.example.com"},
            STORAGES={
                "staticfiles": {
                    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
                }
            },
        )
        overrides.enable()
        self.addCleanup(overrides.disable)

    def log_in(self) -> None:
        user = cast(Any, get_user_model()).objects.create_superuser("nico")
        self.client.force_login(user)

    def test_lists_only_visible_apps_under_the_domain(self) -> None:
        self.log_in()
        response = cast(Any, self.client.get("/admin/"))

        self.assertEqual(
            [
                (section["title"], [str(item["title"]) for item in section["items"]])
                for section in response.context["sections"]
            ],
            [
                ("Personal software", ["Redirects", "Shared sessions", "Zebra"]),
                ("Other web apps", ["My App", "Unnamed"]),
            ],
        )
        self.assertContains(
            response,
            """<a class="launcher-link" href="https://app.example.com/start"
            target="_blank" rel="noopener">
            <span class="material-symbols-outlined text-primary-600
            dark:text-primary-500" aria-hidden="true">rocket</span>
            <span class="font-medium text-important">My App</span></a>""",
            html=True,
        )

    def test_private_apps_open_through_the_login_step(self) -> None:
        self.log_in()
        with override_settings(SSO_HOSTS={"app.example.com"}):
            response = cast(Any, self.client.get("/admin/"))

        self.assertContains(
            response, 'href="/admin/go/?to=https%3A%2F%2Fapp.example.com%2Fstart"'
        )
        self.assertContains(response, 'href="https://example.com/admin/z/"')

    def test_missing_caddyfile_does_not_break_the_admin(self) -> None:
        self.log_in()
        with override_settings(CADDYFILE=Path("/nonexistent")):
            response = cast(Any, self.client.get("/admin/"))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Other web apps")
        self.assertContains(response, "Redirects")

    def test_browser_tab_says_the_name_once_and_has_an_icon(self) -> None:
        self.log_in()
        page = self.client.get("/admin/").content.decode()
        title = page.split("<title>")[1].split("</title>")[0].strip()
        self.assertEqual(title, settings.ADMIN_TITLE)
        self.assertIn("dashboard/favicon.ico", page)

    def test_requires_login(self) -> None:
        response = cast(Any, self.client.get("/admin/"))

        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response.headers["Location"])

    def test_side_menu_matches_the_home_page(self) -> None:
        self.log_in()
        home = cast(Any, self.client.get("/admin/"))
        self.assertNotContains(home, 'id="nav-sidebar"')

        page = cast(Any, self.client.get("/admin/auth/user/"))
        self.assertContains(page, 'id="nav-sidebar"')
        self.assertEqual(
            [
                (group["title"], [(i["title"], i["link"]) for i in group["items"]])
                for group in page.context["sidebar_navigation"]
            ],
            [
                (section["title"], [(i["title"], i["link"]) for i in section["items"]])
                for section in home.context["sections"]
            ],
        )

    def test_redirects_act_like_the_other_apps(self) -> None:
        self.log_in()
        home = self.client.get("/admin/")
        for url in (REDIRECTS, f"{REDIRECTS}add/"):
            self.assertContains(home, f'href="{url}" target="_blank" rel="noopener"')

        for url in (
            REDIRECTS,
            f"{REDIRECTS}add/",
            "/admin/redirects/",
        ):
            with self.subTest(url=url):
                page = self.client.get(url)
                self.assertContains(page, "Log out")
                self.assertNotContains(page, 'id="nav-sidebar"')

    def test_menu_lists_only_pages_the_user_may_open(self) -> None:
        user = cast(Any, get_user_model()).objects.create_user("guest", is_staff=True)
        user.user_permissions.add(Permission.objects.get(codename="view_redirectrule"))
        self.client.force_login(user)

        for url in ("/admin/", REDIRECTS):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, f'href="{REDIRECTS}"')
                self.assertNotContains(response, f'href="{REDIRECTS}add/"')
                self.assertNotContains(response, "/admin/auth/")

    def test_logged_out_pages_have_no_menu(self) -> None:
        response = self.client.get(REDIRECTS, follow=True)

        self.assertContains(response, "Log in")
        self.assertNotContains(response, 'id="nav-sidebar"')
        self.assertNotContains(response, "app.example.com")


class SlidesTests(TestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        overrides = override_settings(
            BASE_HOST="example.com",
            SLIDES_DIR=self.directory,
            STORAGES={
                "staticfiles": {
                    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
                }
            },
        )
        overrides.enable()
        self.addCleanup(overrides.disable)

    def publish(self, name: str, page: str, updated: int) -> None:
        index = self.directory / name / "index.html"
        index.parent.mkdir()
        index.write_text(page)
        os.utime(index, (updated, updated))

    def log_in(self) -> None:
        user = cast(Any, get_user_model()).objects.create_superuser("nico")
        self.client.force_login(user)

    def test_lists_pages_last_updated_first(self) -> None:
        self.publish("old", "<title>Q&amp;A <b></title>", 1)
        self.publish("new deck", "no title", 2)
        (self.directory / "old.pdf").touch()
        (self.directory / "shared").mkdir()
        self.log_in()
        response = cast(Any, self.client.get("/admin/slides/"))

        self.assertEqual(
            [
                (page.title, page.url, page.pdf_url)
                for page in response.context["pages"]
            ],
            [
                ("new deck", "https://slides.example.com/new%20deck/", None),
                (
                    "Q&A <b>",
                    "https://slides.example.com/old/",
                    "https://slides.example.com/old.pdf",
                ),
            ],
        )
        self.assertContains(response, "Q&amp;A &lt;b&gt;")
        self.assertNotContains(response, 'id="nav-sidebar"')

    def test_is_missing_when_its_folder_is_not_set(self) -> None:
        self.log_in()
        with override_settings(SLIDES_DIR=None):
            response = cast(Any, self.client.get("/admin/slides/"))
        self.assertEqual(response.status_code, 404)

    def test_requires_login(self) -> None:
        self.publish("secret", "<title>Secret</title>", 1)
        response = cast(Any, self.client.get("/admin/slides/"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response.headers["Location"])
