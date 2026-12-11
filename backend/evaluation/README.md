# DocuMind RAG evaluation

This lightweight offline evaluator runs fixed questions through the existing `RAGService`; it does not affect the production request path. It reports retrieval relevance, exact source-document accuracy, source precision/recall, answer correctness, and unanswerable-question handling.

The bundled dataset is based on `sample_documents/company_policy.pdf`. Upload that PDF to the evaluation user's document collection before running the baseline dataset. The expected source filenames must match the indexed documents. To evaluate another corpus, provide a JSON dataset with the same fields as `dataset.json`.

From the `backend` directory, run:

```powershell
.\.venv\Scripts\python.exe -m evaluation.run --owner-id 123 --output evaluation\report.md
```

Use `--format json` for machine-readable output, or `--dataset path\to\dataset.json` to select another dataset. The report contains answers and document names retrieved for the selected user, so keep it in an appropriately protected location.

Answer correctness uses explicit fact-phrase alternatives from the dataset; unanswerable answers are checked for a documented abstention phrase. This is intentionally deterministic and does not call an additional evaluation model.
