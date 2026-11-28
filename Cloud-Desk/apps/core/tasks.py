"""Periodic maintenance tasks scheduled through Celery beat."""

from __future__ import annotations

from django.core.management import call_command

from config.celery import app as celery_app


@celery_app.task(name="clouddesk.purge_expired_shares")
def purge_expired_shares_task():
    call_command("purge_expired_shares")


@celery_app.task(name="clouddesk.recompute_usage")
def recompute_usage_task():
    call_command("recompute_usage")
