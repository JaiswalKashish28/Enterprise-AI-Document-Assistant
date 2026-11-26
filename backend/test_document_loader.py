from app.services.document_loader import load_document

files = ["sample_documents/company_policy.txt", "sample_documents/company_policy.pdf", "sample_documents/company_policy.docx"]

for file_path in files:
    print("\n" + "=" * 50)
    print("Testing:", file_path)

    try:
        pages = load_document(file_path)

        for page in pages:
            print("Page:", page["page_number"])
            print("Text:", page["text"])

            print("STATUS: SUCCESS")

    except Exception as error:
        print("STATUS: FAILED")
        print("Error:", error)

