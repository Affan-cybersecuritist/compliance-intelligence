import pytest

from app.services.compliance.evaluator import ControlEvaluator
from app.services.llm.provider import AnthropicProvider, get_llm_provider as _build_provider
from app.core.exceptions import ProviderUnavailableError
from app.models.domain import Control


def test_anthropic_provider_requires_api_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(ProviderUnavailableError):
        AnthropicProvider(api_key=None)


def test_quote_is_verifiable_exact_match():
    assert ControlEvaluator._quote_is_verifiable(
        "Employees must report incidents.",
        "Some text. Employees must report incidents. More text.",
    )


def test_quote_is_verifiable_handles_line_wraps():
    # Source documents often hard-wrap mid-sentence; a real quote shouldn't
    # be rejected just because the model normalized the line break to a space.
    quote = "Employees must report incidents within 24 hours."
    source = "Employees must report incidents\nwithin 24 hours."
    assert ControlEvaluator._quote_is_verifiable(quote, source)


def test_quote_is_verifiable_rejects_fabricated_quote():
    assert not ControlEvaluator._quote_is_verifiable(
        "This sentence does not exist anywhere in the source.",
        "Completely unrelated source text.",
    )


def test_quote_is_verifiable_rejects_none_or_empty():
    assert not ControlEvaluator._quote_is_verifiable(None, "some source")
    assert not ControlEvaluator._quote_is_verifiable("", "some source")


def test_safe_parse_json_strips_markdown_fences():
    ev = ControlEvaluator.__new__(ControlEvaluator)
    parsed = ev._safe_parse_json(
        '```json\n{"verdict": "Met", "confidence": 0.9, '
        '"quoted_evidence": "x", "reasoning": "y"}\n```'
    )
    assert parsed["verdict"] == "Met"


def test_safe_parse_json_falls_back_to_missing_on_bad_json():
    ev = ControlEvaluator.__new__(ControlEvaluator)
    parsed = ev._safe_parse_json("not json at all")
    assert parsed["verdict"] == "Missing"
    assert parsed["confidence"] == 0.0


def test_build_provider_rejects_unknown_provider():
    with pytest.raises(ValueError):
        _build_provider("carrier-pigeon")


def test_build_provider_defaults_to_ollama(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    name, _provider = _build_provider(None)
    assert name == "ollama"


class FakeProvider:
    """Stands in for a real LLM so the guardrail can be tested without any network calls."""

    def __init__(self, response_text):
        self.response_text = response_text

    async def complete(self, system, user):
        return self.response_text


def _evaluator_with_fake_provider(response_text):
    ev = ControlEvaluator.__new__(ControlEvaluator)
    ev.provider_name = "fake"
    ev.provider = FakeProvider(response_text)
    from app.core.metrics import MetricsTracker
    ev.metrics = MetricsTracker()
    return ev


async def test_evaluate_control_downgrades_fabricated_quote_to_missing():
    fake_json = (
        '{"verdict": "Met", "confidence": 0.9, '
        '"quoted_evidence": "This text is not in the document.", "reasoning": "because"}'
    )
    ev = _evaluator_with_fake_provider(fake_json)
    control = Control(id="A.1", name="Test control", theme="Test", description="desc")

    result = await ev.evaluate_control(
        control, ["The actual document text says something else entirely."], framework="ISO27001"
    )

    assert result.verdict == "Missing"
    assert result.quoted_evidence is None
    assert result.confidence == 0.0


async def test_evaluate_control_keeps_verified_quote():
    fake_json = (
        '{"verdict": "Met", "confidence": 0.9, '
        '"quoted_evidence": "the real sentence", "reasoning": "because"}'
    )
    ev = _evaluator_with_fake_provider(fake_json)
    control = Control(id="A.1", name="Test control", theme="Test", description="desc")

    result = await ev.evaluate_control(
        control, ["Context before. the real sentence. Context after."], framework="ISO27001"
    )

    assert result.verdict == "Met"
    assert result.quoted_evidence == "the real sentence"


def test_groq_provider_requires_api_key(monkeypatch):
    from app.core.config import settings
    from app.services.llm.provider import GroqProvider
    monkeypatch.setattr(settings, "GROQ_API_KEY", None)
    with pytest.raises(ProviderUnavailableError):
        GroqProvider(api_key=None)
