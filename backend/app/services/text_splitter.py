from pathlib import Path
import re

def split_text(text: str, chunk_size: int = 500, overlap: int = 100) -> list[str]:
    """ Split text into overlapping chunks.
    Args:
    text: Intput text
    chunk_size: Maximum characters per chunk
    overlap: Characters shared between chunks

    Returns: 
    List of text chunks 
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than 0")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be >= 0 and < chunk_size")

    if not text or not text.strip():
        return []

    chunks = []
    start = 0

    step = chunk_size - overlap

    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        start += step

    return chunks

def split_document(
    pages: list,
    document_name: str,
    chunk_size: int = 500,
    overlap: int = 100
) -> list[dict]:
    """ Split document pages into chunks with metadata. """
    all_chunks = []
    chunk_id = 1
    for page in pages:
        page_text = page["text"]
        page_number = page["page_number"]
        chunks = split_text(
            page_text,
            chunk_size,
            overlap
        )
        for chunk in chunks:
            all_chunks.append({
                "chunk_id": chunk_id,
                "document_name": document_name,
                "page_number": page_number,
                "text": chunk
            })
            chunk_id += 1
    return all_chunks

def split_text_sentence_aware(
    text: str, 
    chunk_size: int = 500,
    overlap: int = 100
) -> list[str]:
    """ Split text while preserving sentence boundaries where possible."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than 0")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("Invalid overlap value")

    if not text or not text.strip():
        return []

    normalized_text = re.sub(r'\s+',' ',text.strip())

    sentences = re.split(r'(?<=[.!?])\s+', normalized_text)

    processed_sentences = []

    for sentence in sentences:
        if len(sentence) <= chunk_size:
            processed_sentences.append(sentence)
            continue

        words = sentence.split()
        current = ""

        for word in words:
            candidate = f"{current}{word}".strip()

            if len(candidate) > chunk_size and current:
                processed_sentences.append(current)
                current = word
            else:
                current = candidate

        if current:
            processed_sentences.append(current)

    chunks = []
    current_sentences = []
    current_length = 0

    for sentence in processed_sentences:
        extra_length = len(sentence) + (1 if current_sentences else 0)
        if current_length + extra_length > chunk_size:
            if current_sentences:
                chunks.append("".join(current_sentences))

            overlap_sentences = []
            overlap_length = 0
            for previous in reversed(current_sentences):
                extra = len(previous) + (1 if overlap_sentences else 0)
                if overlap_length + extra <= overlap:
                    overlap_sentences.insert(0, previous)
                    overlap_length += extra
                else:
                    break
            
            current_sentences = overlap_sentences
            current_length = overlap_length

            if current_length + len(sentence) + (1 if current_sentences else 0) > chunk_size:
                current_sentences = []
                current_length = 0

            if current_sentences:
                current_length += 1
        current_sentences.append(sentence)
        current_length += len(sentence)

    if current_sentences:
        chunks.append("".join(current_sentences))

    return chunks