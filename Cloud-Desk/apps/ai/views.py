"""AI assistant API endpoints."""

from __future__ import annotations

from rest_framework.response import Response
from rest_framework.views import APIView

from apps.ai.models import AIAnalysisResult, AnalysisType
from apps.ai.serializers import AIAnalysisResultSerializer, DocumentExtractionSerializer
from apps.ai.services import analyze_document, request_extraction, semantic_search
from apps.core.exceptions import NotFoundError
from apps.core.permissions import accessible_files


def _visible_file(user, file_id):
    file = accessible_files(user).filter(pk=file_id).first()
    if not file:
        raise NotFoundError("File not found")
    return file


class ExtractionView(APIView):
    def post(self, request):
        file = _visible_file(request.user, request.data.get("file_id"))
        extraction = request_extraction(request.user, file)
        return Response(DocumentExtractionSerializer(extraction).data)


class AnalyzeView(APIView):
    def post(self, request):
        file = _visible_file(request.user, request.data.get("file_id"))
        analysis_type = request.data.get("analysis_type") or AnalysisType.SUMMARY
        if analysis_type not in {choice[0] for choice in AIAnalysisResult._meta.get_field("analysis_type").choices}:
            raise NotFoundError("Unsupported analysis type")
        result = analyze_document(request.user, file, analysis_type, question=request.data.get("question", ""))
        return Response(result)


class AnalysisHistoryView(APIView):
    def get(self, request, pk):
        file = _visible_file(request.user, pk)
        results = AIAnalysisResult.objects.filter(file=file)
        return Response(AIAnalysisResultSerializer(results, many=True).data)


class AISearchView(APIView):
    def get(self, request):
        query = request.query_params.get("q", "")
        workspace_id = request.query_params.get("workspace_id")
        return Response({"query": query, "results": semantic_search(request.user, query, workspace_id=workspace_id)})


class SuggestQuestionsView(APIView):
    def get(self, request, pk):
        file = _visible_file(request.user, pk)
        extension = (file.extension or "").lower()
        questions = [
            "What is the main purpose of this document?",
            "List the key findings or decisions.",
            "What risks or issues are mentioned?",
        ]
        if extension in {".xlsx", ".csv", ".pdf"}:
            questions.append("What numbers or metrics are highlighted?")
        return Response({"questions": questions, "file_id": str(file.pk)})
