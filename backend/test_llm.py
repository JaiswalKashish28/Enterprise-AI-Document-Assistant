from types import SimpleNamespace

from app.services.llm_service import LLMService


def test_generate_answer(monkeypatch):
    captured = {}

    class MockMessages:
        def create(self, **kwargs):
            captured.update(kwargs)
            block = SimpleNamespace(type="text", text="Employees receive 18 days of paid leave annually.")
            return SimpleNamespace(content=[block])

    class MockAnthropicFoundry:
        def __init__(self, **kwargs):
            captured["constructor"] = kwargs
            self.messages = MockMessages()

    monkeypatch.setattr("app.services.llm_service.AnthropicFoundry", MockAnthropicFoundry)

    llm = LLMService()
    answer = llm.generate_answer(
        question="How many paid leaves can employees take?",
        context="Employees are entitled to 18 days of paid leave annually.",
    )

    assert answer == "Employees receive 18 days of paid leave annually."
    assert "Do not invent information" in captured["system"]
    assert "How many paid leaves" in captured["messages"][0]["content"]