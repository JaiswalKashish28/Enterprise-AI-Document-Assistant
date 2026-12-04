from app.services.text_splitter import split_text, split_text_sentence_aware


def test_split_text_overlap():
    chunks = split_text("abcdefghij", chunk_size=6, overlap=2)

    assert chunks == ["abcdef", "efghij", "ij"]


def test_split_text_sentence_aware():
    text = (
        "Employees are entitled to 18 days of paid leave annually. "
        "Employees must submit leave requests three days in advance. "
        "Emergency leave requires approval."
    )

    chunks = split_text_sentence_aware(text, chunk_size=120, overlap=50)

    assert chunks
    assert all(chunk.strip() for chunk in chunks)