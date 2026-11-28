"""Serializers for extraction and AI analysis records."""

from __future__ import annotations

from rest_framework import serializers

from apps.ai.models import AIAnalysisResult, DocumentExtraction


class DocumentExtractionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentExtraction
        fields = (
            "id",
            "file",
            "version",
            "status",
            "text_length",
            "page_count",
            "language",
            "content_checksum",
            "metadata",
            "error_message",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class AIAnalysisResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = AIAnalysisResult
        fields = (
            "id",
            "file",
            "extraction",
            "analysis_type",
            "content",
            "structured_data",
            "grounded_sources",
            "engine",
            "created_at",
        )
        read_only_fields = fields
