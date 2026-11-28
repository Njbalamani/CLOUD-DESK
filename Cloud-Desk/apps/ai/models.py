"""Document text extraction and grounded AI analysis results."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models

from apps.files.models import File, FileVersion


class ExtractionStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    COMPLETED = "completed", "Completed"
    FAILED = "failed", "Failed"


class DocumentExtraction(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    file = models.ForeignKey(File, on_delete=models.CASCADE, related_name="extractions")
    version = models.ForeignKey(
        FileVersion, on_delete=models.CASCADE, null=True, blank=True, related_name="extractions"
    )
    status = models.CharField(max_length=16, choices=ExtractionStatus.choices, default=ExtractionStatus.PENDING)
    extracted_text = models.TextField(blank=True, default="")
    text_length = models.PositiveIntegerField(default=0)
    page_count = models.PositiveIntegerField(null=True, blank=True)
    language = models.CharField(max_length=16, blank=True, default="")
    content_checksum = models.CharField(max_length=64, blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [models.UniqueConstraint(fields=("file", "version"), name="uniq_extraction_file_version")]
        indexes = [models.Index(fields=("file", "status"))]

    def __str__(self) -> str:
        return f"Extraction: {self.file.name} ({self.status})"


class AnalysisType(models.TextChoices):
    SUMMARY = "summary", "Summary"
    TOPICS = "topics", "Topics"
    DESCRIPTION = "description", "Description"
    ASK = "answer", "Answer"


class AIAnalysisResult(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    file = models.ForeignKey(File, on_delete=models.CASCADE, related_name="ai_results")
    extraction = models.ForeignKey(
        DocumentExtraction, on_delete=models.CASCADE, null=True, blank=True, related_name="ai_results"
    )
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    analysis_type = models.CharField(max_length=16, choices=AnalysisType.choices)
    content = models.TextField(blank=True, default="")
    structured_data = models.JSONField(default=dict, blank=True)
    grounded_sources = models.JSONField(default=list, blank=True)
    engine = models.CharField(max_length=80, default="clouddesk-extractive-nlp-v1")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=("file", "analysis_type"))]

    def __str__(self) -> str:
        return f"{self.analysis_type} for {self.file.name}"
