"""
The core evaluation logic: for a single compliance control, ask an LLM
to judge whether the retrieved document text satisfies it — and force
it to either quote real evidence or admit there isn't any.

This is the anti-hallucination layer: no quote = can't claim "Met".

Which model actually answers is a config choice, not a code change:
Ollama (local, free) is used by default; Anthropic's Claude is only
used when explicitly selected via LLM_PROVIDER=anthropic or a
provider= override. The JSON schema and guardrail logic below are
identical either way.
"""

import asyncio
import json
import os
from dataclasses import dataclass, asdict

import anthropic
import httpx
import ollama

ANTHROPIC_MODEL = "claude-sonnet-4-6"
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2")

# Module-level, not per-ControlEvaluator: two concurrent /analyze requests
# would otherwise each get their own limit of 5, allowing up to 10+
# concurrent calls against Ollama/Anthropic instead of the intended cap.
_SEMAPHORE = asyncio.Semaphore(6)


class ProviderUnavailableError(Exception):
    """The configured LLM backend can't be reached or isn't set up correctly
    (Ollama not running, model not pulled, Anthropic key missing/invalid, etc.)."""

SYSTEM_PROMPT = """You are a compliance analyst assistant. You evaluate whether a company's \
security policy document satisfies a specific compliance control.

Rules you must follow strictly:
1. Only judge based on the provided document excerpts — never assume anything not stated.
2. If you claim a control is "Met" or "Partially Met", you MUST quote the exact sentence(s) \
from the excerpts that support this, word-for-word. The quote must come from the document \
excerpts, never from the control requirement text itself — copying the requirement back as \
if it were evidence is not allowed.
3. The quote must be specifically and directly about the topic of THIS control. Do not reuse \
a quote from an unrelated section just because it is real text in the document — if nothing \
in the excerpts specifically addresses this control's topic, the verdict must be "Missing" \
even if other, unrelated sentences are true.
4. If no relevant text exists in the excerpts, the verdict must be "Missing" and \
quoted_evidence must be null. Do not guess or infer from silence.
5. Give a confidence score (0.0-1.0) reflecting how directly the evidence addresses the \
control — vague or tangential mentions should score low even if verdict is "Partially Met".
6. Respond with ONLY valid JSON, no other text, matching this exact schema:

{
  "verdict": "Met" | "Partially Met" | "Missing",
  "confidence": <float 0.0-1.0>,
  "quoted_evidence": "<exact quote from document, or null>",
  "reasoning": "<one sentence explaining the verdict>"
}"""


@dataclass
class ControlResult:
    control_id: str
    control_name: str
    theme: str
    framework: str
    verdict: str
    confidence: float
    quoted_evidence: str | None
    reasoning: str

    def to_dict(self):
        return asdict(self)


class AnthropicProvider:
    """Paid — only used when explicitly selected."""

    def __init__(self, api_key: str | None = None):
        resolved_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not resolved_key:
            raise ProviderUnavailableError(
                "Anthropic API key is missing. Set ANTHROPIC_API_KEY to use provider=anthropic."
            )
        self.client = anthropic.AsyncAnthropic(api_key=resolved_key)

    async def complete(self, system: str, user: str) -> str:
        try:
            response = await self.client.messages.create(
                model=ANTHROPIC_MODEL,
                max_tokens=200,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
        except anthropic.AuthenticationError as e:
            raise ProviderUnavailableError(
                "Anthropic API key is missing or invalid. Set ANTHROPIC_API_KEY."
            ) from e
        except anthropic.APIStatusError as e:
            # Covers rate limits, permission errors, Anthropic-side 5xxs, etc.
            raise ProviderUnavailableError(f"Anthropic API returned an error: {e}") from e
        except anthropic.APIConnectionError as e:
            raise ProviderUnavailableError(f"Could not reach the Anthropic API: {e}") from e
        return response.content[0].text.strip()


class OllamaProvider:
    """Free, local — the default. Requires the Ollama app/service running with OLLAMA_MODEL pulled."""

    def __init__(self, model: str | None = None):
        self.model = model or OLLAMA_MODEL
        self.client = ollama.AsyncClient()

    async def complete(self, system: str, user: str) -> str:
        try:
            response = await self.client.chat(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                format="json",
                options={"num_predict": 128, "temperature": 0.0, "seed": 42, "num_thread": 4},
            )
        except httpx.TransportError as e:
            # Covers connection refused, DNS failure, and timeouts (connect/read/write).
            raise ProviderUnavailableError(
                f"Can't reach Ollama ({e}). Make sure it's running (`ollama serve`) "
                f"and that the model '{self.model}' is pulled (`ollama pull {self.model}`)."
            ) from e
        except ollama.ResponseError as e:
            raise ProviderUnavailableError(
                f"Ollama returned an error: {e}. Is the model '{self.model}' pulled?"
            ) from e
        return response["message"]["content"].strip()


def _build_provider(provider: str | None, api_key: str | None = None):
    name = (provider or os.environ.get("LLM_PROVIDER") or "ollama").lower()
    if name == "anthropic":
        return name, AnthropicProvider(api_key=api_key)
    if name == "ollama":
        return name, OllamaProvider()
    raise ValueError(f"Unknown LLM provider: {name!r} (expected 'ollama' or 'anthropic')")


class ControlEvaluator:
    def __init__(self, provider: str | None = None, api_key: str | None = None):
        self.provider_name, self.provider = _build_provider(provider, api_key)

    async def evaluate_control(
        self,
        control: dict,
        relevant_chunks: list[str],
        framework: str,
    ) -> ControlResult:
        """Evaluates one control against retrieved document chunks."""
        if not relevant_chunks:
            return ControlResult(
                control_id=control["id"],
                control_name=control["name"],
                theme=control.get("theme", ""),
                framework=framework,
                verdict="Missing",
                confidence=0.0,
                quoted_evidence=None,
                reasoning="No relevant policy excerpts found in document.",
            )

        async with _SEMAPHORE:
            # Cap chunk length to keep prompt processing fast
            trimmed_chunks = [c[:800] for c in relevant_chunks[:2]]
            excerpt_text = "\n\n---\n\n".join(trimmed_chunks)

            user_prompt = f"""Control ID: {control['id']}
Control Name: {control['name']}
Control Requirement: {control['description']}

Document excerpts (most relevant sections found):
{excerpt_text}

Evaluate whether this control is Met, Partially Met, or Missing based ONLY on the excerpts above."""

            raw_text = await self.provider.complete(SYSTEM_PROMPT, user_prompt)
            parsed = self._safe_parse_json(raw_text)

            verdict = parsed.get("verdict", "Missing")
            confidence = float(parsed.get("confidence", 0.0))
            quoted_evidence = parsed.get("quoted_evidence")
            reasoning = parsed.get("reasoning", "Could not parse model response.")

            # Code-level guardrail: don't just trust the model's claim that a quote is
            # real. Verify it actually appears in the retrieved excerpts (not, say, the
            # control's own requirement text) before allowing a Met/Partially Met verdict.
            if verdict != "Missing" and not self._quote_is_verifiable(quoted_evidence, excerpt_text):
                reasoning = (
                    f'Quoted evidence could not be verified against the retrieved document '
                    f'text — defaulted to Missing for safety. Model\'s original reasoning: "{reasoning}"'
                )
                verdict = "Missing"
                confidence = 0.0
                quoted_evidence = None

            return ControlResult(
                control_id=control["id"],
                control_name=control["name"],
                theme=control.get("theme", ""),
                framework=framework,
                verdict=verdict,
                confidence=confidence,
                quoted_evidence=quoted_evidence,
                reasoning=reasoning,
            )

    @staticmethod
    def _quote_is_verifiable(quote: str | None, source_text: str) -> bool:
        """Confirms quoted_evidence actually appears in the retrieved excerpts, ignoring
        whitespace, casing, and punctuation differences."""
        if not quote:
            return False
        import re
        norm_quote = " ".join(re.sub(r'[^\w\s]', '', quote.lower()).split())
        norm_source = " ".join(re.sub(r'[^\w\s]', '', source_text.lower()).split())

        if not norm_quote:
            return False
        if norm_quote in norm_source:
            return True

        # Fuzzy sub-phrase check: 80%+ consecutive word overlap
        words = norm_quote.split()
        if len(words) >= 4:
            sub_len = max(3, int(len(words) * 0.8))
            sub_quote = " ".join(words[:sub_len])
            if sub_quote in norm_source:
                return True

        return False

    def _safe_parse_json(self, text: str) -> dict:
        """Strips markdown fences if present and parses JSON, with a safe fallback."""
        cleaned = text.replace("```json", "").replace("```", "").strip()
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            return {
                "verdict": "Missing",
                "confidence": 0.0,
                "quoted_evidence": None,
                "reasoning": "Model returned unparseable output; defaulted to Missing for safety.",
            }

    async def evaluate_all(
        self,
        controls: list[dict],
        retriever,
        framework: str,
        top_k: int = 3,
        on_progress=None,
    ) -> tuple[list[ControlResult], int]:
        """Runs evaluation for every control in parallel (bounded by semaphore).

        Also returns how many controls found zero relevant chunks at all —
        used by the caller to flag documents that don't seem to match any
        of the checklist (e.g. an unrelated file was uploaded by mistake),
        rather than silently presenting a full-looking report scored ~0%.

        `on_progress`, if given, is called (no args) after each individual
        control finishes — lets the caller expose real "N of M done"
        progress instead of the request just looking frozen until every
        control in the batch completes.
        """
        tasks = []
        zero_chunk_count = 0
        for control in controls:
            chunks = retriever.get_relevant_chunks(control["description"], top_k=top_k)
            if not chunks:
                zero_chunk_count += 1
            tasks.append(self._evaluate_control_tracked(control, chunks, framework, on_progress))

        results = await asyncio.gather(*tasks)
        return results, zero_chunk_count

    async def _evaluate_control_tracked(self, control, chunks, framework, on_progress):
        result = await self.evaluate_control(control, chunks, framework)
        if on_progress:
            on_progress()
        return result
