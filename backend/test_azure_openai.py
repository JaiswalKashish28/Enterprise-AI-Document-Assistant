from types import SimpleNamespace

from app.services.azure_openai_service import AzureOpenAIService


def test_generate_answer(monkeypatch):
    captured = {}

    class MockCompletions:
        def create(self, **kwargs):
            captured.update(kwargs)
            message = SimpleNamespace(content="Artificial intelligence enables machine learning tasks.")
            choice = SimpleNamespace(message=message)
            return SimpleNamespace(choices=[choice])

    class MockChat:
        completions = MockCompletions()

    class MockAzureOpenAI:
        def __init__(self, **kwargs):
            captured["constructor"] = kwargs
            self.chat = MockChat()

    monkeypatch.setattr("app.services.azure_openai_service.AzureOpenAI", MockAzureOpenAI)

    service = AzureOpenAIService()
    answer = service.generate_answer(
        question="What is artificial intelligence?",
        context="Artificial intelligence enables machines to perform tasks.",
    )

    assert answer == "Artificial intelligence enables machine learning tasks."
    assert captured["messages"][1]["content"].find("What is artificial intelligence?") >= 0