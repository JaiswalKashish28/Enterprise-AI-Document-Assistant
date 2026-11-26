from pathlib import Path
from pypdf import PdfReader
from docx import Document

def extract_pdf(file_path: str) -> list: 
    """Extract text page by page from a PDF.""" 
    reader = PdfReader(file_path)
    extracted_pages = []

    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or "" 
        extracted_pages.append({
            "page_number": page_number,
            "text": text.strip()
        })
    return extracted_pages

def extract_docx(file_path: str) -> list: 
    """Extract paragraphs from a Word document."""
    document = Document(file_path)
    text = "\n".join(paragraph.text for paragraph in document.paragraphs if paragraph.text.strip())
    return [{
        "page_number": None,
        "text": text
    }]

def extract_txt(file_path: str) -> list: 
    """Extract text from a TXT file."""
    with open(file_path, "r", encoding="utf-8") as file:
        text = file.read()
    return [{
        "page_number": None,
        "text": text.strip()
    }]

def load_document(file_path: str) -> list: 
    """Identify the file type and extract its content."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    extension = path.suffix.lower()
    if extension == ".pdf":
        pages = extract_pdf(file_path)

    elif extension == ".docx":
        pages = extract_docx(file_path)

    elif extension == ".txt":
        pages = extract_txt(file_path)
    else:
        raise ValueError(f"Unsupported file format: {extension}")

    if not any(page["text"] for page in pages):
        raise ValueError("The document contains no extractable text.")

    return pages