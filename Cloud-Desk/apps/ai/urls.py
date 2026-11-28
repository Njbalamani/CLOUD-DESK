"""AI assistant API routes."""

from django.urls import path

from . import views

app_name = "ai_api"

urlpatterns = [
    path("extract/", views.ExtractionView.as_view(), name="extract"),
    path("analyze/", views.AnalyzeView.as_view(), name="analyze"),
    path("search/", views.AISearchView.as_view(), name="ai-search"),
    path("history/<uuid:pk>/", views.AnalysisHistoryView.as_view(), name="analysis-history"),
    path("suggestions/<uuid:pk>/", views.SuggestQuestionsView.as_view(), name="suggestions"),
]
