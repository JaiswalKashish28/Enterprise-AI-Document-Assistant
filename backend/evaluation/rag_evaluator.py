import json
from pathlib import Path


DATASET_PATH = Path(__file__).with_name("dataset.json")
_ABSTENTION_PHRASES = (
    "not available",
    "not specified",
    "no relevant information",
    "not found in the uploaded documents",
    "do not specify",
)


def load_dataset(dataset_path: Path = DATASET_PATH) -> dict:
    with dataset_path.open(encoding="utf-8") as dataset_file:
        dataset = json.load(dataset_file)

    questions = dataset.get("questions")
    if not isinstance(questions, list) or not questions:
        raise ValueError("The evaluation dataset must contain a non-empty questions list.")

    required_fields = {
        "id",
        "question",
        "expected_answer",
        "expected_answer_facts",
        "expected_source_documents",
        "answerable",
    }
    for index, item in enumerate(questions):
        if not isinstance(item, dict) or not required_fields.issubset(item):
            raise ValueError(f"Evaluation question {index + 1} is missing required fields.")
        for field in ("id", "question", "expected_answer"):
            if not isinstance(item[field], str) or not item[field].strip():
                raise ValueError(
                    f"Evaluation question {item['id']} must define {field} as a non-empty string."
                )
        if not isinstance(item["answerable"], bool):
            raise ValueError(f"Evaluation question {item['id']} must define answerable as a boolean.")
        fact_groups = item["expected_answer_facts"]
        if not isinstance(fact_groups, list) or any(
            not isinstance(group, list)
            or not group
            or any(not isinstance(term, str) or not term.strip() for term in group)
            for group in fact_groups
        ):
            raise ValueError(
                f"Evaluation question {item['id']} must define expected_answer_facts "
                "as lists of non-empty phrase alternatives."
            )
        if item["answerable"] and not fact_groups:
            raise ValueError(
                f"Answerable evaluation question {item['id']} must include expected answer facts."
            )
        expected_sources = item["expected_source_documents"]
        if not isinstance(expected_sources, list) or any(
            not isinstance(name, str) or not name.strip() for name in expected_sources
        ):
            raise ValueError(
                f"Evaluation question {item['id']} must define expected_source_documents "
                "as a list of non-empty filenames."
            )
    return dataset


def _document_name(value: str) -> str:
    return value.replace("\\", "/").rsplit("/", 1)[-1].casefold()


def _answer_has_facts(answer: str, fact_groups: list[list[str]]) -> bool:
    normalized_answer = answer.casefold()
    return bool(fact_groups) and all(
        any(term.casefold() in normalized_answer for term in alternatives)
        for alternatives in fact_groups
    )


def _is_abstention(answer: str) -> bool:
    normalized_answer = answer.casefold()
    return any(phrase in normalized_answer for phrase in _ABSTENTION_PHRASES)


def _rate(numerator: int, denominator: int) -> float | None:
    if not denominator:
        return None
    return numerator / denominator


def evaluate_rag(rag_service, dataset: dict, owner_id: int) -> dict:
    """Run the dataset through the existing owner-scoped RAG service."""
    per_question = []
    answerable_questions = 0
    relevant_answerable_questions = 0
    exact_source_matches = 0
    correct_answers = 0
    unanswerable_questions = 0
    unanswerable_abstentions = 0
    unanswerable_retrieval_empty = 0
    correctly_handled_unanswerables = 0
    expected_source_count = 0
    retrieved_source_count = 0
    matched_source_count = 0

    for item in dataset["questions"]:
        response = rag_service.ask_document(item["question"], owner_id=owner_id)
        answer = str(response.get("answer") or "")
        sources = response.get("sources") or []
        expected_sources = {
            _document_name(name) for name in item["expected_source_documents"]
        }
        retrieved_sources = set()
        for source in sources:
            if not isinstance(source, dict):
                continue
            name = source.get("filename") or source.get("document_name")
            if name:
                retrieved_sources.add(_document_name(str(name)))

        source_hits = expected_sources & retrieved_sources
        retrieval_relevant = (
            bool(source_hits) if item["answerable"] else not retrieved_sources
        )
        source_document_accuracy = expected_sources == retrieved_sources

        if item["answerable"]:
            answer_correct = _answer_has_facts(answer, item["expected_answer_facts"])
            answerable_questions += 1
            relevant_answerable_questions += bool(source_hits)
        else:
            answer_abstained = _is_abstention(answer)
            answer_correct = answer_abstained
            retrieval_empty = not retrieved_sources
            unanswerable_questions += 1
            unanswerable_abstentions += answer_abstained
            unanswerable_retrieval_empty += retrieval_empty
            correctly_handled_unanswerables += answer_abstained and retrieval_empty

        exact_source_matches += source_document_accuracy
        correct_answers += answer_correct
        expected_source_count += len(expected_sources)
        retrieved_source_count += len(retrieved_sources)
        matched_source_count += len(source_hits)

        per_question.append({
            "id": item["id"],
            "question": item["question"],
            "answerable": item["answerable"],
            "expected_answer": item["expected_answer"],
            "answer": answer,
            "expected_source_documents": sorted(expected_sources),
            "retrieved_source_documents": sorted(retrieved_sources),
            "retrieval_relevant": retrieval_relevant,
            "source_document_accuracy": source_document_accuracy,
            "answer_correct": answer_correct,
            "unanswerable_abstained": (
                answer_abstained if not item["answerable"] else None
            ),
            "unanswerable_retrieval_empty": (
                retrieval_empty if not item["answerable"] else None
            ),
            "unanswerable_handled": (
                answer_abstained and retrieval_empty
                if not item["answerable"]
                else None
            ),
        })

    question_count = len(per_question)
    return {
        "dataset": dataset.get("name", "DocuMind RAG evaluation"),
        "metrics": {
            "question_count": question_count,
            "retrieval_relevance_rate": _rate(
                relevant_answerable_questions,
                answerable_questions,
            ),
            "source_document_accuracy_rate": _rate(exact_source_matches, question_count),
            "source_document_precision": _rate(matched_source_count, retrieved_source_count),
            "source_document_recall": _rate(matched_source_count, expected_source_count),
            "answer_correctness_rate": _rate(correct_answers, question_count),
            "unanswerable_abstention_rate": _rate(
                unanswerable_abstentions,
                unanswerable_questions,
            ),
            "unanswerable_retrieval_empty_rate": _rate(
                unanswerable_retrieval_empty,
                unanswerable_questions,
            ),
            "unanswerable_handling_rate": _rate(
                correctly_handled_unanswerables,
                unanswerable_questions,
            ),
        },
        "questions": per_question,
    }


def format_markdown_report(report: dict) -> str:
    def format_rate(value):
        return "N/A" if value is None else f"{value:.1%}"

    def cell(value):
        return str(value).replace("|", "\\|").replace("\n", " ")

    metrics = report["metrics"]
    lines = [
        f"# RAG Evaluation: {report['dataset']}",
        "",
        "## Aggregate metrics",
        "",
        "| Metric | Result |",
        "| --- | ---: |",
        f"| Questions | {metrics['question_count']} |",
        f"| Retrieval relevance (answerable questions) | {format_rate(metrics['retrieval_relevance_rate'])} |",
        f"| Exact source-document accuracy | {format_rate(metrics['source_document_accuracy_rate'])} |",
        f"| Source-document precision | {format_rate(metrics['source_document_precision'])} |",
        f"| Source-document recall | {format_rate(metrics['source_document_recall'])} |",
        f"| Answer correctness | {format_rate(metrics['answer_correctness_rate'])} |",
        f"| Unanswerable abstention | {format_rate(metrics['unanswerable_abstention_rate'])} |",
        f"| Unanswerable retrieval empty | {format_rate(metrics['unanswerable_retrieval_empty_rate'])} |",
        f"| Unanswerable handling | {format_rate(metrics['unanswerable_handling_rate'])} |",
        "",
        "Answer correctness is measured with dataset fact phrases and abstention indicators, not an LLM judge.",
        "",
        "## Per-question results",
        "",
        "| ID | Question | Answer correct | Retrieval relevant | Sources exact | Abstained | Retrieval empty | Unanswerable handled | Expected sources | Retrieved sources | Answer |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |",
    ]
    for item in report["questions"]:
        lines.append(
            "| "
            + " | ".join([
                cell(item["id"]),
                cell(item["question"]),
                str(item["answer_correct"]),
                str(item["retrieval_relevant"]),
                str(item["source_document_accuracy"]),
                "N/A" if item["unanswerable_abstained"] is None else str(item["unanswerable_abstained"]),
                "N/A" if item["unanswerable_retrieval_empty"] is None else str(item["unanswerable_retrieval_empty"]),
                "N/A" if item["unanswerable_handled"] is None else str(item["unanswerable_handled"]),
                cell(", ".join(item["expected_source_documents"]) or "N/A"),
                cell(", ".join(item["retrieved_source_documents"]) or "N/A"),
                cell(item["answer"]),
            ])
            + " |"
        )
    return "\n".join(lines) + "\n"
