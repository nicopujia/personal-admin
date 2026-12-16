from __future__ import annotations

from django.db import models


class AppPass(models.Model):
    """Lets one admin session open the other apps, through a cookie they all receive.

    Only the token's hash is stored, and the pass works only while its session does.
    """

    token_hash = models.CharField(max_length=64, primary_key=True)
    session_key = models.CharField(max_length=40, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
