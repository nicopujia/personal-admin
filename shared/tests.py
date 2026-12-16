from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, cast

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from shared.logic import delete_files

LIST = "/admin/shared/sharedsession/"


class SharedSessionTests(TestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        (self.directory / "pages").mkdir()
        for slug in ("one", "two", "three"):
            page = self.directory / "public" / slug
            (page / "img").mkdir(parents=True)
            (page / "img" / "1.png").touch()
            (page / "index.html").write_text(f"<title>Talk {slug}</title>")
            (self.directory / "pages" / f"{slug}.json").touch()
        overrides = override_settings(
            SESSIONS_DIR=self.directory,
            BASE_HOST="example.com",
            STORAGES={
                "staticfiles": {
                    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
                }
            },
        )
        overrides.enable()
        self.addCleanup(overrides.disable)
        user = cast(Any, get_user_model()).objects.create_superuser("nico")
        self.client.force_login(user)

    def published(self) -> set[str]:
        pages = {path.name for path in (self.directory / "public").iterdir()}
        notes = {path.stem for path in (self.directory / "pages").iterdir()}
        self.assertEqual(pages, notes)
        return pages

    def test_list_follows_the_files(self) -> None:
        response = self.client.get(LIST)
        self.assertContains(response, "Talk one")
        self.assertContains(response, 'href="https://sessions.example.com/one/"')

        delete_files(self.directory, "one")
        self.assertNotContains(self.client.get(LIST), "Talk one")

    def test_search(self) -> None:
        response = self.client.get(LIST, {"q": "two"})
        self.assertContains(response, "Talk two")
        self.assertNotContains(response, "Talk one")

    def test_deletes_the_selected_pages_after_confirmation(self) -> None:
        self.client.get(LIST)
        data = {"action": "delete_selected", "_selected_action": ["one", "two"]}
        self.assertContains(self.client.post(LIST, data), "Talk one")
        self.assertEqual(self.published(), {"one", "two", "three"})

        self.client.post(LIST, {**data, "post": "yes"})
        self.assertEqual(self.published(), {"three"})

    def test_deletes_one_page_from_its_own_view(self) -> None:
        self.client.get(LIST)
        self.assertContains(self.client.get(f"{LIST}one/change/"), f"{LIST}one/delete/")
        self.client.post(f"{LIST}one/delete/", {"post": "yes"})
        self.assertEqual(self.published(), {"two", "three"})

    def test_never_deletes_outside_the_pages_folder(self) -> None:
        for slug in ("", ".", "..", "../pages", "one/img", "/tmp"):
            with self.subTest(slug=slug), self.assertRaises(ValueError):
                delete_files(self.directory, slug)
        self.assertEqual(self.published(), {"one", "two", "three"})

    def test_requires_login(self) -> None:
        self.client.logout()
        self.client.post(f"{LIST}one/delete/", {"post": "yes"})
        self.assertEqual(self.published(), {"one", "two", "three"})
        self.assertEqual(cast(Any, self.client.get(LIST)).status_code, 302)
