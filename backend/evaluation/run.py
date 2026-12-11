import argparse
import json
from pathlib import Path

from evaluation.rag_evaluator import (
    DATASET_PATH,
    evaluate_rag,
    format_markdown_report,
    load_dataset,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate DocuMind's existing RAG pipeline.")
    parser.add_argument("--owner-id", required=True, type=int, help="User ID whose indexed documents to evaluate.")
    parser.add_argument("--dataset", type=Path, default=DATASET_PATH)
    parser.add_argument("--output", type=Path, help="Optional path for the generated report.")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    args = parser.parse_args()

    from app.services.rag_service import RAGService

    dataset = load_dataset(args.dataset)
    report = evaluate_rag(RAGService(), dataset, owner_id=args.owner_id)
    output = (
        format_markdown_report(report)
        if args.format == "markdown"
        else json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    )

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output, encoding="utf-8")
    else:
        print(output, end="")


if __name__ == "__main__":
    main()
