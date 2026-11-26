from app.services.text_splitter import split_text_sentence_aware

text = """
Employees are entitled to 18 days of paid leave anually.
Employees must submit leave request at least 3 working days in advance.
Emergency leave can be requested with manager approval.
Unused leave is subject to company policy.
"""

chunks = split_text_sentence_aware(text, chunk_size = 120, overlap = 50)

for index, chunk in enumerate(chunks, start=1):
    print(f"\n--- Chunk {index} ---")
    print(chunk)
    print("Character:", len(chunk))