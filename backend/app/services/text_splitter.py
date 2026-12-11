import re


_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+")


def _normalized_source_with_offsets(source_text: str) -> tuple[str, list[int]]:
    characters = []
    source_offsets = []
    for token_index, token in enumerate(re.finditer(r"\S+", source_text)):
        if token_index:
            characters.append(" ")
            source_offsets.append(token.start())
        for offset in range(token.start(), token.end()):
            characters.append(source_text[offset])
            source_offsets.append(offset)
    return "".join(characters), source_offsets


def _citation_reference_for_chunk(
    source_text: str,
    chunk_text: str,
    citation_references: list[str] | None,
    table_references: list[dict | None] | None,
    search_from: int,
) -> tuple[str | None, list[dict], int]:
    if not citation_references:
        return None, [], search_from

    normalized_source, source_offsets = _normalized_source_with_offsets(source_text)
    chunk_start = normalized_source.find(chunk_text, search_from)
    if chunk_start < 0:
        return None, [], search_from

    source_start = source_offsets[chunk_start]
    source_end = source_offsets[chunk_start + len(chunk_text) - 1]
    first_line = source_text.count("\n", 0, source_start)
    last_line = source_text.count("\n", 0, source_end)
    references = []
    chunk_table_references = []
    for line_index in range(first_line, last_line + 1):
        if line_index < len(citation_references):
            reference = citation_references[line_index]
            if reference not in references:
                references.append(reference)
            if table_references and line_index < len(table_references):
                table_reference = table_references[line_index]
                if table_reference and table_reference not in chunk_table_references:
                    chunk_table_references.append(table_reference)
    return "; ".join(references) or None, chunk_table_references, chunk_start + 1


def _separate_docx_table_rows(page: dict) -> list[dict]:
    table_references = page.get("table_references")
    citation_references = page.get("citation_references")
    lines = page["text"].splitlines()
    if (
        not table_references
        or not any(table_references)
        or len(lines) != len(table_references)
        or len(lines) != len(citation_references or [])
    ):
        return [page]

    segments = []
    paragraph_lines = []
    paragraph_citations = []

    def flush_paragraphs():
        if paragraph_lines:
            segments.append({
                "page_number": page.get("page_number"),
                "text": "\n".join(paragraph_lines),
                "citation_references": paragraph_citations[:],
                "table_references": [None] * len(paragraph_lines),
            })
            paragraph_lines.clear()
            paragraph_citations.clear()

    for line, citation, table_reference in zip(
        lines,
        citation_references,
        table_references,
    ):
        if table_reference:
            flush_paragraphs()
            segments.append({
                "page_number": page.get("page_number"),
                "text": line,
                "citation_references": [citation],
                "table_references": [table_reference],
            })
        else:
            paragraph_lines.append(line)
            paragraph_citations.append(citation)
    flush_paragraphs()
    return segments


def _sentence_fragments(text: str, chunk_size: int) -> list[tuple[str, bool]]:
    fragments = []
    sentences = [sentence for sentence in _SENTENCE_BOUNDARY.split(text) if sentence]

    for sentence in sentences:
        separator_before = bool(fragments)
        if len(sentence) <= chunk_size:
            fragments.append((sentence, separator_before))
            continue

        remaining = sentence
        while len(remaining) > chunk_size:
            split_at = remaining.rfind(" ", 0, chunk_size + 1)
            if split_at > 0:
                fragments.append((remaining[:split_at], separator_before))
                remaining = remaining[split_at + 1:]
                separator_before = True
            else:
                fragments.append((remaining[:chunk_size], separator_before))
                remaining = remaining[chunk_size:]
                separator_before = False
        fragments.append((remaining, separator_before))

    return fragments


def _overlap_suffix(text: str, overlap: int) -> str:
    if overlap == 0:
        return ""

    sentences = [sentence for sentence in _SENTENCE_BOUNDARY.split(text) if sentence]
    selected = []
    selected_length = 0
    for sentence in reversed(sentences):
        length = selected_length + len(sentence) + (1 if selected else 0)
        if length > overlap:
            break
        selected.insert(0, sentence)
        selected_length = length
    if selected:
        return " ".join(selected)

    suffix_start = len(text) - overlap
    suffix = text[suffix_start:]
    if suffix_start > 0 and not text[suffix_start - 1].isspace():
        first_space = suffix.find(" ")
        if first_space < 0:
            return ""
        suffix = suffix[first_space + 1:]
    return suffix.strip()


def split_text_sentence_aware(
    text: str,
    chunk_size: int = 500,
    overlap: int = 100,
) -> list[str]:
    """Split text at sentence boundaries where possible, with bounded overlap."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than 0")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be >= 0 and < chunk_size")
    if not text or not text.strip():
        return []

    normalized_text = re.sub(r"\s+", " ", text.strip())
    fragments = _sentence_fragments(normalized_text, chunk_size)
    chunks = []
    current = ""

    for fragment, separator_before in fragments:
        separator = " " if current and separator_before else ""
        candidate = f"{current}{separator}{fragment}"
        if len(candidate) <= chunk_size:
            current = candidate
            continue

        if current:
            chunks.append(current)

        prefix = _overlap_suffix(current, overlap)
        separator = " " if prefix and separator_before else ""
        if len(prefix) + len(separator) + len(fragment) > chunk_size:
            prefix = ""
            separator = ""
        current = f"{prefix}{separator}{fragment}"

    if current:
        chunks.append(current)

    return chunks


def split_text(text: str, chunk_size: int = 500, overlap: int = 100) -> list[str]:
    """Split text into sentence-aware overlapping chunks."""
    return split_text_sentence_aware(text, chunk_size, overlap)


def split_document(
    pages: list,
    document_name: str,
    chunk_size: int = 500,
    overlap: int = 100,
    document_id: int | None = None,
    user_id: int | None = None,
    filename: str | None = None,
    created_at: str | None = None,
) -> list[dict]:
    """Split document pages into chunks while preserving their metadata."""
    all_chunks = []
    chunk_id = 1
    for source_page in pages:
        for page in _separate_docx_table_rows(source_page):
            chunks = split_text(page["text"], chunk_size, overlap)
            citation_search_from = 0
            for chunk in chunks:
                chunk_metadata = {
                    "chunk_id": chunk_id,
                    "chunk_index": chunk_id,
                    "document_name": document_name,
                    "filename": filename or document_name,
                    "page_number": page.get("page_number"),
                    "text": chunk,
                }
                citation_reference, table_references, citation_search_from = _citation_reference_for_chunk(
                    page["text"],
                    chunk,
                    page.get("citation_references"),
                    page.get("table_references"),
                    citation_search_from,
                )
                if citation_reference:
                    chunk_metadata["citation_reference"] = citation_reference
                if table_references:
                    chunk_metadata["table_references"] = table_references
                if document_id is not None:
                    chunk_metadata["document_id"] = document_id
                if user_id is not None:
                    chunk_metadata["user_id"] = user_id
                if created_at is not None:
                    chunk_metadata["created_at"] = created_at
                all_chunks.append(chunk_metadata)
                chunk_id += 1
    return all_chunks
