"""Celery tasks for background document processing."""

from __future__ import annotations

import logging

from celery import shared_task

from apps.ai.services import extract_document
from apps.files.models import File, FileVersion

logger = logging.getLogger(__name__)


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_jitter=True, max_retries=3)
def process_document_extraction(self, file_id: str, version_id: str):
    try:
        file = File.objects.get(pk=file_id)
        version = FileVersion.objects.get(pk=version_id, file=file)
    except (File.DoesNotExist, FileVersion.DoesNotExist):
        logger.warning("Skipping extraction for missing file %s version %s", file_id, version_id)
        return {"status": "skipped"}
    extraction = extract_document(file, version)
    return {"status": extraction.status, "extraction_id": str(extraction.pk)}
