from django.contrib import admin
from django.urls import path, re_path

from dashboard.views import admin_index
from notepad.views import download_attachment
from redirects import views
from sso import views as sso_views

urlpatterns = [
    path("", views.home_page, name="home_page"),
    path("admin", views.admin_root, name="admin_root_no_slash"),
    path(
        "admin/notepad/files/<path:name>",
        download_attachment,
        name="notepad_attachment",
    ),
    path("admin/go/", sso_views.go, name="sso_go"),
    path("sso/verify", sso_views.verify),
    path("sso/actual/needs-bootstrap", sso_views.actual_login_methods),
    path("sso/actual/login", sso_views.actual_login),
    path("admin/", admin.site.admin_view(admin_index)),
    path("admin/", admin.site.urls),
    path("healthz", views.healthz, name="healthz"),
    re_path(r"^(?P<source_path>.+)$", views.public_redirect, name="public_redirect"),
]
