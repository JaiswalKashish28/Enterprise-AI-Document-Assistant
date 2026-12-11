import pytest

from app.services.text_splitter import split_document, split_text, split_text_sentence_aware


def test_short_text_remains_one_chunk():
    text = "A short, complete sentence."

    assert split_text(text, chunk_size=80, overlap=10) == [text]


def test_long_paragraph_chunks_at_sentence_boundaries():
    text = (
        "Sentence one is complete. "
        "Sentence two is complete. "
        "Sentence three is complete."
    )

    chunks = split_text_sentence_aware(text, chunk_size=35, overlap=0)

    assert chunks == [
        "Sentence one is complete.",
        "Sentence two is complete.",
        "Sentence three is complete.",
    ]
    assert " ".join(chunks) == text


def test_punctuation_marks_are_preserved_at_sentence_boundaries():
    text = "Really? Absolutely! Let’s continue."

    chunks = split_text(text, chunk_size=18, overlap=0)

    assert chunks == ["Really?", "Absolutely!", "Let’s continue."]


def test_oversized_sentence_and_word_are_safely_split():
    text = "An unusuallylongwordwithoutspaces follows."

    chunks = split_text(text, chunk_size=8, overlap=0)

    assert chunks
    assert all(0 < len(chunk) <= 8 for chunk in chunks)
    assert "".join(chunk.replace(" ", "") for chunk in chunks) == text.replace(" ", "")


def test_overlap_reuses_complete_previous_sentence_when_it_fits():
    text = "Sentence one ends. Sentence two ends. Sentence three ends."

    chunks = split_text(text, chunk_size=40, overlap=20)

    assert chunks == [
        "Sentence one ends. Sentence two ends.",
        "Sentence two ends. Sentence three ends.",
    ]


@pytest.mark.parametrize("text", ["", "  \n\t  "])
def test_empty_input_returns_no_chunks(text):
    assert split_text(text) == []


def test_split_document_preserves_names_page_numbers_and_chunk_ids():
    pages = [
        {"page_number": 2, "text": "First page sentence. Another sentence."},
        {"page_number": None, "text": "Document-level text."},
    ]

    chunks = split_document(
        pages,
        document_name="policy.txt",
        chunk_size=25,
        overlap=0,
        document_id=42,
        user_id=731,
        filename="policy.txt",
        created_at="2026-12-10T00:00:00+00:00",
    )

    assert [chunk["chunk_id"] for chunk in chunks] == list(range(1, len(chunks) + 1))
    assert {chunk["document_name"] for chunk in chunks} == {"policy.txt"}
    assert {chunk["filename"] for chunk in chunks} == {"policy.txt"}
    assert {chunk["document_id"] for chunk in chunks} == {42}
    assert {chunk["user_id"] for chunk in chunks} == {731}
    assert {chunk["created_at"] for chunk in chunks} == {"2026-12-10T00:00:00+00:00"}
    assert [chunk["page_number"] for chunk in chunks] == [2, 2, None]
    assert [chunk["chunk_index"] for chunk in chunks] == [1, 2, 3]
    assert all(chunk["text"] for chunk in chunks)


def test_split_document_handles_missing_page_number():
    chunks = split_document(
        [{"text": "Text with no page reference."}],
        document_name="legacy.txt",
        chunk_size=50,
        overlap=0,
    )

    assert chunks[0]["page_number"] is None


def test_split_document_maps_text_chunks_to_original_line_references():
    pages = [{
        "page_number": None,
        "text": "A first line with detail.\nA second line with more detail.",
        "citation_references": ["Line 1", "Line 2"],
    }]

    chunks = split_document(
        pages,
        document_name="notes.txt",
        chunk_size=40,
        overlap=0,
    )

    assert [chunk["citation_reference"] for chunk in chunks] == [
        "Line 1",
        "Line 2",
    ]


def test_split_document_maps_docx_chunks_to_section_and_paragraph_references():
    pages = [{
        "page_number": None,
        "text": "Leave Policy\nEmployees receive paid leave.",
        "citation_references": [
            "Section: Leave Policy",
            "Paragraph 1 (Section: Leave Policy)",
        ],
    }]

    chunks = split_document(
        pages,
        document_name="policy.docx",
        chunk_size=80,
        overlap=0,
    )

    assert chunks[0]["citation_reference"] == (
        "Section: Leave Policy; Paragraph 1 (Section: Leave Policy)"
    )


def test_split_document_preserves_structured_docx_table_references():
    pages = [{
        "page_number": None,
        "text": "Leave Policy\nAnnual leave | 18 days\nRequest notice | 3 working days",
        "citation_references": [
            "Section: Leave Policy",
            "Table 1, row 1 (Section: Leave Policy)",
            "Table 1, row 2 (Section: Leave Policy)",
        ],
        "table_references": [
            None,
            {"table_number": 1, "row_number": 1},
            {"table_number": 1, "row_number": 2},
        ],
    }]

    chunks = split_document(
        pages,
        document_name="policy.docx",
        chunk_size=100,
        overlap=0,
    )

    assert len(chunks) == 3
    assert chunks[0]["text"] == "Leave Policy"
    assert chunks[1]["text"] == "Annual leave | 18 days"
    assert chunks[1]["table_references"] == [
        {"table_number": 1, "row_number": 1},
    ]
    assert chunks[2]["text"] == "Request notice | 3 working days"
    assert chunks[2]["table_references"] == [
        {"table_number": 1, "row_number": 2},
    ]
