"""Offline, grounded NLP: extraction, summarization, topics and semantic search.

All generated answers are derived only from text extracted from uploaded
documents. Each result stores the exact source sentences it used so that
answers can be traced back to the file.
"""

from __future__ import annotations

import io
import math
import re
import zipfile
from collections import Counter
from typing import Iterable

from django.db import transaction

from apps.ai.models import AIAnalysisResult, AnalysisType, DocumentExtraction, ExtractionStatus
from apps.audit.context import log_action
from apps.core.exceptions import ForbiddenError, NotFoundError
from apps.core.permissions import accessible_files, can_view_file
from apps.core.storage import read_bytes
from apps.files.models import File, FileVersion

STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "can",
    "do",
    "for",
    "from",
    "has",
    "have",
    "how",
    "i",
    "in",
    "is",
    "it",
    "its",
    "of",
    "on",
    "or",
    "our",
    "that",
    "the",
    "their",
    "this",
    "to",
    "was",
    "we",
    "were",
    "what",
    "when",
    "where",
    "which",
    "who",
    "why",
    "will",
    "with",
    "you",
    "your",
    "about",
    "please",
    "explain",
    "give",
    "tell",
    "summarize",
    "summary",
    "document",
    "file",
    "show",
    "find",
}
SYNONYMS = {
    "cost": {"price", "expense", "spending", "budget"},
    "price": {"cost", "expense", "spending"},
    "income": {"revenue", "earnings", "sales"},
    "revenue": {"income", "earnings", "sales"},
    "user": {"customer", "client", "person"},
    "customer": {"user", "client", "person"},
    "risk": {"danger", "issue", "problem", "threat"},
    "security": {"privacy", "protection", "safety"},
    "increase": {"growth", "rise", "grew", "higher"},
    "decrease": {"decline", "drop", "lower", "fall"},
    "meeting": {"discussion", "call", "session"},
    "deadline": {"due", "timeline", "schedule"},
    "project": {"plan", "initiative", "task"},
}


def latest_extraction(file: File) -> DocumentExtraction | None:
    return (
        DocumentExtraction.objects.filter(file=file, status=ExtractionStatus.COMPLETED).order_by("-created_at").first()
    )


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    result = []
    for word in words:
        if len(word) < 3 or word in STOPWORDS or word.isdigit():
            continue
        stem = word
        for suffix in ("ations", "ation", "ingly", "ment", "ments", "ing", "ed", "es", "s"):
            if len(stem) > 5 and stem.endswith(suffix):
                stem = stem[: -len(suffix)]
                break
        result.append(stem)
    return result


def _expand(tokens: Iterable[str]) -> set[str]:
    expanded = set(tokens)
    for token in list(expanded):
        expanded.update(SYNONYMS.get(token, set()))
    return expanded


def _sentences(text: str) -> list[dict]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", _normalise(text))
    sentences = []
    offset = 0
    for part in parts:
        clean = part.strip()
        if len(clean) >= 25:
            sentences.append({"text": clean, "offset": text.find(clean, offset)})
            offset = text.find(clean, offset) + len(clean)
    return sentences


def _extract_plain(data: bytes) -> tuple[str, dict]:
    for encoding in ("utf-8", "utf-16", "cp1252", "latin-1"):
        try:
            text = data.decode(encoding)
            return text, {"encoding": encoding}
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace"), {"encoding": "utf-8-replace"}


def _extract_pdf(data: bytes) -> tuple[str, dict]:
    try:
        from pypdf import PdfReader
    except ImportError:
        from PyPDF2 import PdfReader
    reader = PdfReader(io.BytesIO(data))
    pages = [(page.extract_text() or "") for page in reader.pages]
    return "\n".join(pages), {"page_count": len(pages)}


def _extract_docx(data: bytes) -> tuple[str, dict]:
    from docx import Document

    document = Document(io.BytesIO(data))
    paragraphs = [paragraph.text for paragraph in document.paragraphs if paragraph.text.strip()]
    for table in document.tables:
        for row in table.rows:
            values = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if values:
                paragraphs.append(" | ".join(values))
    return "\n".join(paragraphs), {"paragraph_count": len(paragraphs)}


def _extract_ooxml(data: bytes) -> tuple[str, dict]:
    text_parts = []
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for name in archive.namelist():
            if not name.endswith(".xml") or "/media/" in name:
                continue
            if "sharedStrings" in name or "slide" in name.lower() or "worksheet" in name.lower():
                raw = archive.read(name).decode("utf-8", errors="ignore")
                text_parts.extend(re.findall(r"<t[^>]*>(.*?)</t>", raw, flags=re.DOTALL))
    cleaned = [re.sub(r"<[^>]+>", "", part).strip() for part in text_parts]
    return " ".join(part for part in cleaned if part), {"ooxml_parts": len(text_parts)}


def _extract_image(data: bytes) -> tuple[str, dict]:
    from PIL import Image

    image = Image.open(io.BytesIO(data))
    info = {"width": image.width, "height": image.height, "format": image.format}
    ocr_text = ""
    try:
        import pytesseract

        ocr_text = pytesseract.image_to_string(image)
    except (ImportError, Exception):
        pass
    parts = [f"Image: {image.format} {image.width} by {image.height} pixels."]
    if ocr_text.strip():
        parts.append(ocr_text.strip())
    return "\n".join(parts), info


def _extract_content(file: File, data: bytes) -> tuple[str, dict]:
    ext = (file.extension or "").lower()
    if ext == ".pdf":
        return _extract_pdf(data)
    if ext == ".docx":
        return _extract_docx(data)
    if ext in {".xlsx", ".pptx"}:
        return _extract_ooxml(data)
    if file.is_image:
        return _extract_image(data)
    if file.is_textual or ext in {".doc", ".rtf", ".csv"}:
        return _extract_plain(data)
    return "", {"unsupported": True}


def detect_language(text: str) -> str:
    if re.search(r"[\u4e00-\u9fff]", text):
        return "zh"
    if re.search(r"[\u0400-\u04ff]", text):
        return "ru"
    if re.search(r"[\u0600-\u06ff]", text):
        return "ar"
    return "en" if re.search(r"[a-zA-Z]", text) else "unknown"


@transaction.atomic
def extract_document(file: File, version: FileVersion | None = None, *, force: bool = False) -> DocumentExtraction:
    """Persist extracted text for a file version."""
    version = version or file.current_version
    if not version:
        raise NotFoundError("File version not found")
    existing = DocumentExtraction.objects.filter(file=file, version=version).first()
    if (
        existing
        and existing.status == ExtractionStatus.COMPLETED
        and existing.content_checksum == version.checksum_sha256
        and not force
    ):
        return existing
    extraction, _ = DocumentExtraction.objects.get_or_create(
        file=file,
        version=version,
        defaults={"status": ExtractionStatus.PENDING},
    )
    try:
        data = read_bytes(version.storage_key)
        text, metadata = _extract_content(file, data)
        text = _normalise(text)
        extraction.extracted_text = text
        extraction.text_length = len(text)
        extraction.page_count = metadata.get("page_count")
        extraction.language = detect_language(text)
        extraction.content_checksum = version.checksum_sha256
        extraction.metadata = metadata
        extraction.status = ExtractionStatus.COMPLETED
        extraction.error_message = ""
    except Exception as exc:
        extraction.status = ExtractionStatus.FAILED
        extraction.error_message = str(exc)[:1000]
        extraction.metadata = {"error_type": type(exc).__name__}
    extraction.save()
    return extraction


def request_extraction(user, file: File) -> DocumentExtraction:
    if not can_view_file(user, file):
        raise ForbiddenError("You cannot extract text from this file")
    return extract_document(file, force=False)


def _ranked_sentences(text: str, focus: set[str] | None = None, limit: int = 5) -> list[dict]:
    sentences = _sentences(text)
    if not sentences:
        return []
    term_counts = Counter()
    for sentence in sentences:
        term_counts.update(_tokens(sentence["text"]))
    focus = focus or set(term_counts)
    scores = []
    for index, sentence in enumerate(sentences):
        tokens = _tokens(sentence["text"])
        if not tokens:
            continue
        overlap = sum(1 for token in tokens if token in focus)
        uniqueness = sum(1.0 / math.sqrt(term_counts[token]) for token in tokens if token in focus)
        position_bonus = 0.35 if index < 2 else 0.0
        length_penalty = 0.0 if 40 <= len(sentence["text"]) <= 320 else 0.15
        scores.append((uniqueness + overlap * 0.25 + position_bonus - length_penalty, index, sentence))
    scores.sort(key=lambda item: (-item[0], item[1]))
    return [sentence for _, _, sentence in scores[:limit]]


def _sources(sentences: list[dict]) -> list[dict]:
    return [{"text": item["text"], "offset": item["offset"]} for item in sentences]


def _make_summary(file: File, extraction: DocumentExtraction, user=None) -> dict:
    text = extraction.extracted_text
    if not text:
        content = "No machine-readable text could be extracted from this document."
        return {"content": content, "sources": []}
    sentences = _ranked_sentences(text, limit=4)
    sentences.sort(key=lambda item: item["offset"])
    content = " ".join(item["text"] for item in sentences)
    result = AIAnalysisResult.objects.create(
        file=file,
        extraction=extraction,
        requested_by=user,
        analysis_type=AnalysisType.SUMMARY,
        content=content,
        structured_data={"sentence_count": len(sentences)},
        grounded_sources=_sources(sentences),
    )
    return {"id": str(result.pk), "content": content, "sources": _sources(sentences)}


def _make_topics(file: File, extraction: DocumentExtraction, user=None) -> dict:
    counts = Counter(_tokens(extraction.extracted_text))
    topics = [{"term": term, "weight": count} for term, count in counts.most_common(12)]
    content = ", ".join(topic["term"] for topic in topics) or "No topics detected"
    result = AIAnalysisResult.objects.create(
        file=file,
        extraction=extraction,
        requested_by=user,
        analysis_type=AnalysisType.TOPICS,
        content=content,
        structured_data={"topics": topics},
        grounded_sources=_sources(_ranked_sentences(extraction.extracted_text, limit=3)),
    )
    return {"id": str(result.pk), "content": content, "topics": topics}


def _make_description(file: File, extraction: DocumentExtraction, user=None) -> dict:
    sentences = _ranked_sentences(extraction.extracted_text, limit=2)
    sentences.sort(key=lambda item: item["offset"])
    content = _normalise(" ".join(item["text"] for item in sentences))[:400]
    if not content:
        content = f"{file.name}: no machine-readable text available."
    result = AIAnalysisResult.objects.create(
        file=file,
        extraction=extraction,
        requested_by=user,
        analysis_type=AnalysisType.DESCRIPTION,
        content=content,
        structured_data={},
        grounded_sources=_sources(sentences),
    )
    return {"id": str(result.pk), "content": content}


def _make_answer(file: File, extraction: DocumentExtraction, question: str, user=None) -> dict:
    focus = _expand(_tokens(question))
    if not focus:
        return {"content": "Please provide a specific question.", "sources": []}
    sentences = _ranked_sentences(extraction.extracted_text, focus=focus, limit=3)
    if not sentences or not any(token in _expand(_tokens(item["text"])) for item in sentences for token in focus):
        content = "The document does not contain enough evidence to answer that question."
        sources = []
    else:
        sentences.sort(key=lambda item: item["offset"])
        content = " ".join(item["text"] for item in sentences)
        sources = _sources(sentences)
    result = AIAnalysisResult.objects.create(
        file=file,
        extraction=extraction,
        requested_by=user,
        analysis_type=AnalysisType.ASK,
        content=content,
        structured_data={"question": question},
        grounded_sources=sources,
    )
    return {"id": str(result.pk), "content": content, "sources": sources}


ANALYZERS = {
    AnalysisType.SUMMARY: _make_summary,
    AnalysisType.TOPICS: _make_topics,
    AnalysisType.DESCRIPTION: _make_description,
}


def analyze_document(user, file: File, analysis_type: str, *, question: str = "") -> dict:
    if not can_view_file(user, file):
        raise ForbiddenError("You cannot analyze this file")
    supported = {choice[0] for choice in AIAnalysisResult._meta.get_field("analysis_type").choices}
    if analysis_type not in supported:
        raise NotFoundError("Unsupported analysis type")
    extraction = request_extraction(user, file)
    log_action(user, f"ai.{analysis_type}", workspace=file.workspace, file=file, target_type="file", target_id=file.pk)
    if analysis_type == AnalysisType.ASK:
        return _make_answer(file, extraction, question, user=user)
    return ANALYZERS[analysis_type](file, extraction, user=user)


def _idf(corpus: list[Counter]) -> dict[str, float]:
    total = len(corpus) or 1
    document_frequency = Counter()
    for counter in corpus:
        document_frequency.update(counter.keys())
    return {term: math.log((1 + total) / (1 + frequency)) + 1 for term, frequency in document_frequency.items()}


def semantic_search(user, query: str, *, workspace_id=None, limit: int = 20) -> list[dict]:
    """Rank accessible documents using weighted term similarity over extracted text."""
    query_terms = _expand(_tokens(query))
    if not query_terms:
        return []
    files = accessible_files(user).select_related("workspace", "folder")
    if workspace_id:
        files = files.filter(workspace_id=workspace_id)
    files = list(files[:500])
    counters: dict[str, Counter] = {}
    for file in files:
        extraction = latest_extraction(file)
        if extraction and extraction.extracted_text:
            counters[str(file.pk)] = Counter(_tokens(extraction.extracted_text))
    idf = _idf(list(counters.values()))
    results = []
    for file in files:
        counter = counters.get(str(file.pk))
        if not counter:
            continue
        score = sum(
            (1 + math.log(count)) * idf.get(term, 1.0) for term, count in counter.items() if term in query_terms
        )
        if score <= 0:
            continue
        name_bonus = 2.0 if any(term in _tokens(file.name) for term in query_terms) else 0.0
        sentences = _sentences(latest_extraction(file).extracted_text)
        best = (
            max(
                sentences,
                key=lambda s: sum(1 for t in _tokens(s["text"]) if t in query_terms),
                default={"text": "", "offset": 0},
            )
            if sentences
            else {"text": "", "offset": 0}
        )
        results.append(
            {
                "id": str(file.pk),
                "name": file.name,
                "workspace": file.workspace.name,
                "workspace_id": str(file.workspace_id),
                "folder": file.folder.name if file.folder else None,
                "mime_type": file.mime_type,
                "size_bytes": file.size_bytes,
                "score": round(score + name_bonus, 4),
                "snippet": best["text"][:300],
                "source": {"text": best["text"][:300], "offset": best["offset"]},
            }
        )
    results.sort(key=lambda item: (-item["score"], item["name"]))
    return results[:limit]
