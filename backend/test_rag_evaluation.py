from evaluation.rag_evaluator import (
    DATASET_PATH,
    evaluate_rag,
    format_markdown_report,
    load_dataset,
)


class FakeRAGService:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def ask_document(self, question, owner_id):
        self.calls.append((question, owner_id))
        return self.responses[question]


def test_bundled_dataset_has_representative_answerable_and_unanswerable_questions():
    dataset = load_dataset(DATASET_PATH)

    assert len(dataset["questions"]) >= 5
    assert any(item["answerable"] for item in dataset["questions"])
    assert any(not item["answerable"] for item in dataset["questions"])
    assert all(item["expected_answer"] for item in dataset["questions"])
    assert all("expected_source_documents" in item for item in dataset["questions"])


def test_dataset_rejects_answerable_questions_without_answer_facts(tmp_path):
    dataset_path = tmp_path / "dataset.json"
    dataset_path.write_text(
        """{
          "questions": [{
            "id": "missing-facts",
            "question": "What is the policy?",
            "expected_answer": "The policy is available.",
            "expected_answer_facts": [],
            "expected_source_documents": ["policy.txt"],
            "answerable": true
          }]
        }""",
        encoding="utf-8",
    )

    try:
        load_dataset(dataset_path)
    except ValueError as error:
        assert "must include expected answer facts" in str(error)
    else:
        raise AssertionError("Expected malformed answerable dataset question to be rejected.")


def test_evaluator_reports_per_question_results_and_aggregate_metrics():
    dataset = {
        "name": "unit test dataset",
        "questions": [
            {
                "id": "good",
                "question": "How many leave days?",
                "expected_answer": "18 days of paid leave.",
                "expected_answer_facts": [["18 days"], ["paid leave"]],
                "expected_source_documents": ["company_policy.pdf"],
                "answerable": True,
            },
            {
                "id": "wrong-source",
                "question": "Who approves leave?",
                "expected_answer": "A manager approves leave.",
                "expected_answer_facts": [["manager"]],
                "expected_source_documents": ["policy.txt"],
                "answerable": True,
            },
            {
                "id": "unknown",
                "question": "What is the remote-work allowance?",
                "expected_answer": "The documents do not specify this.",
                "expected_answer_facts": [],
                "expected_source_documents": [],
                "answerable": False,
            },
        ],
    }
    service = FakeRAGService({
        "How many leave days?": {
            "answer": "Employees receive 18 days of paid leave.",
            "sources": [{"filename": "company_policy.pdf"}],
        },
        "Who approves leave?": {
            "answer": "A manager approves leave.",
            "sources": [{"document_name": "other.txt"}],
        },
        "What is the remote-work allowance?": {
            "answer": "No relevant information found.",
            "sources": [],
        },
    })

    report = evaluate_rag(service, dataset, owner_id=71)

    assert service.calls == [(item["question"], 71) for item in dataset["questions"]]
    assert report["metrics"] == {
        "question_count": 3,
        "retrieval_relevance_rate": 0.5,
        "source_document_accuracy_rate": 2 / 3,
        "source_document_precision": 0.5,
        "source_document_recall": 0.5,
        "answer_correctness_rate": 1.0,
        "unanswerable_abstention_rate": 1.0,
        "unanswerable_retrieval_empty_rate": 1.0,
        "unanswerable_handling_rate": 1.0,
    }
    assert report["questions"][1]["retrieval_relevant"] is False
    assert report["questions"][1]["source_document_accuracy"] is False
    assert report["questions"][2]["unanswerable_handled"] is True

    markdown = format_markdown_report(report)
    assert "Aggregate metrics" in markdown
    assert "Per-question results" in markdown
    assert "wrong-source" in markdown
    assert "Unanswerable handling" in markdown


def test_unanswerable_response_with_claimed_answer_is_marked_incorrect():
    dataset = {
        "questions": [{
            "id": "unknown",
            "question": "What is the office dress code?",
            "expected_answer": "The documents do not specify this.",
            "expected_answer_facts": [],
            "expected_source_documents": [],
            "answerable": False,
        }],
    }
    service = FakeRAGService({
        "What is the office dress code?": {
            "answer": "Employees must wear formal clothing.",
            "sources": [],
        },
    })

    report = evaluate_rag(service, dataset, owner_id=71)

    assert report["questions"][0]["answer_correct"] is False
    assert report["questions"][0]["unanswerable_handled"] is False


def test_unanswerable_abstention_is_separate_from_irrelevant_retrieval():
    dataset = {
        "questions": [{
            "id": "unknown",
            "question": "How many remote-work days are allowed?",
            "expected_answer": "The documents do not specify this.",
            "expected_answer_facts": [],
            "expected_source_documents": [],
            "answerable": False,
        }],
    }
    service = FakeRAGService({
        "How many remote-work days are allowed?": {
            "answer": "The information is not available in the uploaded document.",
            "sources": [{"filename": "company_policy.pdf"}],
        },
    })

    report = evaluate_rag(service, dataset, owner_id=71)

    question = report["questions"][0]
    assert question["answer_correct"] is True
    assert question["unanswerable_abstained"] is True
    assert question["unanswerable_retrieval_empty"] is False
    assert question["unanswerable_handled"] is False
    assert report["metrics"]["unanswerable_abstention_rate"] == 1.0
    assert report["metrics"]["unanswerable_retrieval_empty_rate"] == 0.0
    assert report["metrics"]["unanswerable_handling_rate"] == 0.0


def test_answerable_question_with_no_grading_facts_is_not_vacuously_correct():
    dataset = {
        "questions": [{
            "id": "missing-facts",
            "question": "What is in the policy?",
            "expected_answer": "The policy has leave details.",
            "expected_answer_facts": [],
            "expected_source_documents": [],
            "answerable": True,
        }],
    }
    service = FakeRAGService({
        "What is in the policy?": {"answer": "Any answer.", "sources": []},
    })

    report = evaluate_rag(service, dataset, owner_id=71)

    assert report["questions"][0]["answer_correct"] is False
