from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, cast
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.http import HttpResponse
from django.test import Client, TestCase, override_settings

from sso.forms import MAX_FAILURES
from sso.logic import COOKIE

PAGE = {"Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"}
FETCH = {"Sec-Fetch-Mode": "cors", "Sec-Fetch-Site": "same-origin"}


class SsoTests(TestCase):
    def setUp(self) -> None:
        cache.clear()
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        directory = Path(temporary.name)
        config = directory / "config.xml"
        config.write_text(
            "<configuration><gui><apikey>k3y</apikey></gui></configuration>"
        )
        account_db = directory / "account.sqlite"
        connection = sqlite3.connect(account_db)
        connection.execute("CREATE TABLE sessions (token TEXT, auth_method TEXT)")
        connection.execute("INSERT INTO sessions VALUES ('actual-token', 'password')")
        connection.commit()
        connection.close()
        overrides = override_settings(
            BASE_URL="https://example.com",
            BASE_HOST="example.com",
            ALLOWED_HOSTS=["*"],
            SSO_HOSTS={"files.example.com", "desktop.example.com"},
            SYNCTHING_HOST="files.example.com",
            SYNCTHING_CONFIG=config,
            ACTUAL_ACCOUNT_DB=account_db,
            STORAGES={
                "staticfiles": {
                    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
                }
            },
        )
        overrides.enable()
        self.addCleanup(overrides.disable)
        self.user = cast(Any, get_user_model()).objects.create_superuser(
            "nico", password="right"
        )

    def get_pass(self) -> str:
        self.client.force_login(self.user)
        return self.client.get("/admin/go/").cookies[COOKIE].value

    def verify(self, token: str = "", host: str = "files.example.com", **headers: str):
        # A separate browser jar, because only the pass reaches the apps.
        client = Client()
        client.cookies[COOKIE] = token
        return cast(
            Any,
            client.get("/sso/verify", headers={"Host": host} | headers),
        )

    def test_pass_cookie_is_shared_and_protected(self) -> None:
        self.client.force_login(self.user)
        cookie = self.client.get("/admin/").cookies[COOKIE]
        self.assertEqual(cookie["domain"], "example.com")
        self.assertTrue(cookie["httponly"] and cookie["secure"])
        self.assertNotIn(self.client.session.session_key, cookie.value)

    def test_pass_opens_apps_and_only_syncthing_gets_its_key(self) -> None:
        token = self.get_pass()
        files = self.verify(token, **FETCH)
        desktop = self.verify(token, "desktop.example.com", **PAGE)
        self.assertEqual((files.status_code, files["X-API-Key"]), (204, "k3y"))
        self.assertEqual(desktop.status_code, 204)
        self.assertNotIn("X-API-Key", desktop)

    def test_visitors_are_sent_to_the_login_or_refused(self) -> None:
        for token in ("", "made-up"):
            page = self.verify(token, **PAGE, **{"X-Forwarded-Uri": "/a?b=c"})
            self.assertEqual(page.status_code, 302)
            self.assertEqual(
                page["Location"],
                "https://example.com/admin/go/?to=https%3A%2F%2Ffiles.example.com%2Fa%3Fb%3Dc",
            )
            self.assertNotIn("X-API-Key", page)
            self.assertEqual(self.verify(token, **FETCH).status_code, 401)

    def test_unknown_host_is_refused(self) -> None:
        token = self.get_pass()
        self.assertEqual(self.verify(token, "evil.com", **PAGE).status_code, 403)

    def test_other_sites_cannot_use_the_pass(self) -> None:
        token = self.get_pass()
        for headers in (
            {"Origin": "https://other.example.com"},
            {"Sec-Fetch-Mode": "cors", "Sec-Fetch-Site": "same-site"},
            PAGE | {"Sec-Fetch-Site": "cross-site", "X-Forwarded-Method": "POST"},
            {
                "Sec-Fetch-Mode": "navigate",
                "Sec-Fetch-Dest": "iframe",
                "Sec-Fetch-Site": "same-site",
            },
        ):
            self.assertEqual(self.verify(token, **headers).status_code, 403, headers)
        link = PAGE | {"Sec-Fetch-Site": "same-site"}
        self.assertEqual(self.verify(token, **link).status_code, 204)

    def test_logout_and_password_change_cancel_the_pass(self) -> None:
        token = self.get_pass()
        self.client.post("/admin/logout/")
        self.assertEqual(self.verify(token, **FETCH).status_code, 401)

        token = self.get_pass()
        self.user.set_password("new")
        self.user.save()
        self.assertEqual(self.verify(token, **FETCH).status_code, 401)

    def test_staff_who_are_not_the_owner_get_nothing(self) -> None:
        self.user = cast(Any, get_user_model()).objects.create_user(
            "helper", password="x", is_staff=True
        )
        self.assertEqual(self.verify(self.get_pass(), **FETCH).status_code, 401)

    def test_go_needs_login_and_only_leads_to_known_apps(self) -> None:
        target = "https://files.example.com/x"
        anonymous = cast(Any, self.client.get("/admin/go/", {"to": target}))
        self.assertIn("/admin/login/", anonymous["Location"])
        self.client.force_login(self.user)
        for to, expected in {
            target: target,
            "https://evil.com/": "/admin/",
            "https://files.example.com@evil.com/": "/admin/",
            "http://files.example.com/": "/admin/",
            "//evil.com": "/admin/",
        }.items():
            response = cast(Any, self.client.get("/admin/go/", {"to": to}))
            self.assertEqual(response["Location"], expected)

    def post_actual(self, token: str, **body: str) -> Any:
        client = Client(enforce_csrf_checks=True)
        client.cookies[COOKIE] = token
        return client.post(
            "/sso/actual/login",
            json.dumps(body),
            content_type="application/json",
            headers={"Host": "finances.example.com"},
        )

    def test_actual_signs_in_only_the_admin(self) -> None:
        signed_in = self.post_actual(self.get_pass(), loginMethod="header")
        self.assertEqual(signed_in.json()["data"]["token"], "actual-token")
        visitor = self.post_actual("", loginMethod="header")
        self.assertEqual(visitor.json()["status"], "error")
        self.assertNotContains(visitor, "actual-token")

    def test_actual_still_checks_typed_passwords_itself(self) -> None:
        with patch("sso.views.ask_actual", return_value=HttpResponse("{}")) as ask:
            self.post_actual("", loginMethod="password", password="x")
        self.assertEqual(ask.call_args.args[1], "/account/login")

    def test_actual_offers_automatic_login_only_to_the_admin(self) -> None:
        password = {"method": "password", "active": 1, "displayName": "Password"}
        reply = {
            "data": {"loginMethod": "password", "availableLoginMethods": [password]}
        }

        def ask(*_: object) -> HttpResponse:
            return HttpResponse(json.dumps(reply), content_type="application/json")

        client = Client()
        with patch("sso.views.ask_actual", side_effect=ask):
            path = "/sso/actual/needs-bootstrap"
            visitor = cast(Any, client.get(path)).json()
            client.cookies[COOKIE] = self.get_pass()
            admin = cast(Any, client.get(path)).json()
        self.assertEqual(visitor, reply)
        self.assertEqual(admin["data"]["loginMethod"], "header")
        # Actual's page signs in with the first active method in this list.
        methods = [m["method"] for m in admin["data"]["availableLoginMethods"]]
        self.assertEqual(methods, ["header", "password"])

    def log_in(self, password: str, ip: str) -> int:
        return (
            Client()
            .post(
                "/admin/login/",
                {"username": "nico", "password": password},
                headers={"X-Client-IP": ip},
            )
            .status_code
        )

    def test_wrong_passwords_lock_out_that_visitor_only(self) -> None:
        for _ in range(MAX_FAILURES):
            self.assertEqual(self.log_in("wrong", "2001:db8::1"), 200)
        self.assertEqual(self.log_in("right", "2001:db8::2"), 200)
        self.assertEqual(self.log_in("right", "192.0.2.1"), 302)
