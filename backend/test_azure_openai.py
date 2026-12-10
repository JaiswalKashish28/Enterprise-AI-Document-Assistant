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


def test_extract_text_from_image_uses_configured_vision_deployment(monkeypatch):
    captured = {}

    class MockCompletions:
        def create(self, **kwargs):
            captured.update(kwargs)
            message = SimpleNamespace(content="Recognized document text")
            return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    class MockChat:
        completions = MockCompletions()

    class MockAzureOpenAI:
        def __init__(self, **kwargs):
            self.chat = MockChat()

    monkeypatch.setattr("app.services.azure_openai_service.AzureOpenAI", MockAzureOpenAI)

    service = AzureOpenAIService()
    text = service.extract_text_from_image("data:image/jpeg;base64,ZmFrZQ==")

    assert text == "Recognized document text"
    assert captured["model"] == service.deployment_name
    assert captured["messages"][1]["content"][1]["image_url"]["url"].startswith(
        "data:image/jpeg;base64,"
    )