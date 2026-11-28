"""AI record administration."""

from django.contrib import admin

from .models import AIAnalysisResult, DocumentExtraction


@admin.register(DocumentExtraction)
class DocumentExtractionAdmin(admin.ModelAdmin):
    list_display = ("file", "version", "status", "text_length", "language", "updated_at")
    list_filter = ("status", "language")
    search_fields = ("file__name", "extracted_text")
    readonly_fields = ("created_at", "updated_at")


@admin.register(AIAnalysisResult)
class AIAnalysisResultAdmin(admin.ModelAdmin):
    list_display = ("file", "analysis_type", "engine", "created_at")
    list_filter = ("analysis_type", "engine")
    search_fields = ("file__name", "content")
    readonly_fields = ("created_at",)
