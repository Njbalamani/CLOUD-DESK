"""Document extraction, grounded AI and semantic search tests."""

from __future__ import annotations

import io

from django.core.files.uploadedfile import SimpleUploadedFile
from docx import Document
from rest_framework.test import APIClient, APITestCase

from apps.ai.models import AIAnalysisResult, DocumentExtraction, ExtractionStatus
from apps.core.test_utils import register, upload

CONTENT = (
    "CloudDesk improves document security. "
    "The platform uses private object storage and role-based permissions. "
    "Semantic search helps users find revenue reports quickly. "
    "Revenue increased by twelve percent in the third quarter."
)


class AITests(APITestCase):
    def setUp(self):
        self.client = APIClient()
        register(self.client, "ai@example.com")
        self.file_id = upload(self.client, "strategy.txt", CONTENT.encode())["file"]["id"]

    def test_extraction_is_completed_on_upload(self):
        extraction = DocumentExtraction.objects.get(file_id=self.file_id)
        self.assertEqual(extraction.status, ExtractionStatus.COMPLETED)
        self.assertIn("private object storage", extraction.extracted_text)

    def test_summarization_is_grounded_in_source_sentences(self):
        response = self.client.post(
            "/api/v1/ai/analyze/", {"file_id": self.file_id, "analysis_type": "summary"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["content"])
        for source in response.data["sources"]:
            self.assertIn(source["text"], CONTENT)
        self.assertEqual(AIAnalysisResult.objects.filter(file_id=self.file_id, analysis_type="summary").count(), 1)

    def test_question_answer_uses_document_evidence(self):
        response = self.client.post(
            "/api/v1/ai/analyze/",
            {"file_id": self.file_id, "analysis_type": "answer", "question": "What increased in the third quarter?"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("Revenue increased", response.data["content"])

    def test_semantic_search_returns_relevant_document(self):
        response = self.client.get("/api/v1/ai/search/?q=revenue+growth")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(response.data["results"][0]["id"], self.file_id)

    def test_docx_text_extraction(self):
        document = Document()
        document.add_paragraph("The onboarding policy requires multi factor authentication.")
        buffer = io.BytesIO()
        document.save(buffer)
        uploaded = SimpleUploadedFile("policy.docx", buffer.getvalue())
        response = self.client.post("/api/v1/files/", {"file": uploaded}, format="multipart")
        self.assertEqual(response.status_code, 201, response.data)
        extraction = DocumentExtraction.objects.get(file_id=response.data["file"]["id"])
        self.assertEqual(extraction.status, ExtractionStatus.COMPLETED)
        self.assertIn("multi factor authentication", extraction.extracted_text)
