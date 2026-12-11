import math
import json
import re

from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorStore
from app.services.azure_openai_service import AzureOpenAIService


_STOP_WORDS = {
    "what", "is", "are", "the", "a", "an", "of", "and", "or", "for", "to", "in",
    "on", "how", "many", "much", "does", "do", "can", "per", "with", "be",
    "allowed", "it",
}
_SEMANTIC_WEIGHT = 0.75
_KEYWORD_WEIGHT = 0.25
_MAX_COSINE_DISTANCE = 0.85
_MIN_RELEVANCE_SCORE = 0.25
_RELATIVE_SCORE_FLOOR = 0.75
_RETRIEVAL_CANDIDATE_K = 20
_MAX_CONTEXT_CHUNKS = 3
_TABLE_REFERENCE_PATTERN = re.compile(r"\bTable\s+(\d+),\s*row\s+(\d+)\b", re.IGNORECASE)


def _citation_table_references(metadata: dict) -> list[dict[str, int]]:
    raw_references = metadata.get("table_references")
    if isinstance(raw_references, str):
        try:
            raw_references = json.loads(raw_references)
        except json.JSONDecodeError:
            raw_references = None

    references = []
    if isinstance(raw_references, list):
        for reference in raw_references:
            if not isinstance(reference, dict):
                continue
            table_number = reference.get("table_number")
            row_number = reference.get("row_number")
            if (
                isinstance(table_number, int)
                and not isinstance(table_number, bool)
                and isinstance(row_number, int)
                and not isinstance(row_number, bool)
                and table_number > 0
                and row_number > 0
            ):
                normalized = {
                    "table_number": table_number,
                    "row_number": row_number,
                }
                if normalized not in references:
                    references.append(normalized)

    if not references:
        for table_number, row_number in _TABLE_REFERENCE_PATTERN.findall(
            str(metadata.get("citation_reference") or "")
        ):
            reference = {
                "table_number": int(table_number),
                "row_number": int(row_number),
            }
            if reference not in references:
                references.append(reference)
    return references


def rerank_results(question: str, results: list) -> list:
    question_words = set(re.findall(r"\b[a-zA-Z0-9]+\b", question.casefold()))
    question_words -= _STOP_WORDS
    for item in results:
        chunk_text = (item.get("text") or "").casefold()
        chunk_words = set(re.findall(r"\b[a-zA-Z0-9]+\b", chunk_text))
        if question_words:
            keyword_score = len(question_words & chunk_words) / len(question_words)
        else:
            keyword_score = 0
        try:
            distance = float(item.get("distance", 1.0))
        except (TypeError, ValueError):
            distance = math.inf
        if not math.isfinite(distance):
            distance = math.inf
        semantic_score = max(0, min(1, 1 - distance))
        item["rerank_score"] = _SEMANTIC_WEIGHT * semantic_score + _KEYWORD_WEIGHT * keyword_score
    return sorted(results, key=lambda item: item["rerank_score"], reverse=True)


def _filter_relevant_results(results: list) -> list:
    candidates = []
    for result in results:
        try:
            distance = float(result.get("distance", 1.0))
        except (TypeError, ValueError):
            continue
        if math.isfinite(distance) and distance <= _MAX_COSINE_DISTANCE:
            candidates.append(result)

    if not candidates:
        return []

    threshold = max(
        _MIN_RELEVANCE_SCORE,
        candidates[0]["rerank_score"] * _RELATIVE_SCORE_FLOOR,
    )
    return [result for result in candidates if result["rerank_score"] >= threshold]


def _document_key(result: dict):
    metadata = result.get("metadata") or {}
    document_id = metadata.get("document_id")
    if document_id is not None:
        return ("id", document_id)
    document_name = metadata.get("document_name") or metadata.get("filename")
    if document_name:
        return ("name", document_name)
    return ("result", id(result))


def _select_diverse_results(results: list, limit: int) -> list:
    selected = []
    selected_ids = set()
    seen_documents = set()

    for result in results:
        key = _document_key(result)
        if key in seen_documents:
            continue
        selected.append(result)
        selected_ids.add(id(result))
        seen_documents.add(key)
        if len(selected) == limit:
            return selected

    for result in results:
        if id(result) in selected_ids:
            continue
        selected.append(result)
        if len(selected) == limit:
            break
    return selected


class RAGService:
    def __init__(self):
        self.embedding_service = EmbeddingService()
        self.vector_store = VectorStore()
        self.llm_service = AzureOpenAIService()

    def ask_document(self, question: str, owner_id: int) -> dict:
        query_embedding = (
            self.embedding_service.generate_query_embeddings(question)
        )
        retrieved_results = self.vector_store.search(
            query_embedding,
            top_k=_RETRIEVAL_CANDIDATE_K,
            owner_id=owner_id,
        )
        ranked_results = rerank_results(question, retrieved_results)
        relevant_results = _filter_relevant_results(ranked_results)
        results = _select_diverse_results(relevant_results, _MAX_CONTEXT_CHUNKS)

        if not results:
            return {
                "answer": "No relevant information found.",
                "sources": []
            }
        context_parts = []
        sources = []

        for result in results:
            metadata = result.get("metadata") or {}
            source = metadata.get("document_name") or metadata.get("filename") or "Unknown"
            filename = metadata.get("filename") or source
            page = metadata.get("page_number")
            user_id = metadata.get("user_id")
            if user_id is None:
                user_id = metadata.get("owner_id")
            chunk_index = metadata.get("chunk_index")
            if chunk_index is None:
                chunk_index = metadata.get("chunk_id")
            text = result.get("text", "")
            citation_reference = metadata.get("citation_reference")
            table_references = _citation_table_references(metadata)
            location = (
                f"Page: {page}" if page is not None
                else citation_reference or "Location unavailable"
            )
            context_parts.append(f"Source: {source}, {location}\n{text}")

            sources.append({
                "document_name": source,
                "filename": filename,
                "document_id": metadata.get("document_id"),
                "user_id": user_id,
                "chunk_index": chunk_index,
                "page_number": page,
                "citation_reference": citation_reference,
                "table_references": table_references,
                "text": text,
                "metadata": dict(metadata),
            })
        context = "\n\n".join(context_parts)
        answer = self.llm_service.generate_answer(question=question, context=context)

        return {
            "answer": answer,
            "sources": sources
        }