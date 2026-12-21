import asyncio
import json
import re

from app.models.domain import Control, ComplianceResult
from app.services.llm.provider import get_llm_provider, _SEMAPHORE
from app.core.metrics import track_time, MetricsTracker
from app.core.logger import logger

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

class ControlEvaluator:
    def __init__(self, provider: str | None = None, api_key: str | None = None, metrics_tracker: MetricsTracker = None):
        self.provider_name, self.provider = get_llm_provider(provider, api_key)
        self.metrics = metrics_tracker or MetricsTracker()

    async def evaluate_control(
        self,
        control: Control,
        relevant_chunks: list[str],
        framework: str,
    ) -> ComplianceResult:
        if not relevant_chunks:
            self.metrics.increment("evidence_verification_failures")
            return ComplianceResult(
                control_id=control.id,
                control_name=control.name,
                theme=control.theme or "",
                framework=framework,
                verdict="Missing",
                confidence=0.0,
                quoted_evidence=None,
                reasoning="No relevant policy excerpts found in document."
            )

        async with _SEMAPHORE:
            # Cap chunk length to keep prompt processing fast
            trimmed_chunks = [c[:800] for c in relevant_chunks[:2]]
            excerpt_text = "\n\n---\n\n".join(trimmed_chunks)

            user_prompt = f"""Control ID: {control.id}
Control Name: {control.name}
Control Requirement: {control.description}

Document excerpts (most relevant sections found):
{excerpt_text}

Evaluate whether this control is Met, Partially Met, or Missing based ONLY on the excerpts above."""

            start_time = asyncio.get_event_loop().time()
            raw_text = await self.provider.complete(SYSTEM_PROMPT, user_prompt)
            latency_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            self.metrics.add_time("llm_latency_ms", latency_ms)

            parsed = self._safe_parse_json(raw_text)

            verdict = parsed.get("verdict", "Missing")
            confidence = float(parsed.get("confidence", 0.0))
            quoted_evidence = parsed.get("quoted_evidence")
            reasoning = parsed.get("reasoning", "Could not parse model response.")

            if verdict != "Missing" and not self._quote_is_verifiable(quoted_evidence, excerpt_text):
                reasoning = (
                    f'Quoted evidence could not be verified against the retrieved document '
                    f'text — defaulted to Missing for safety. Model\'s original reasoning: "{reasoning}"'
                )
                verdict = "Missing"
                confidence = 0.0
                quoted_evidence = None

            return ComplianceResult(
                control_id=control.id,
                control_name=control.name,
                theme=control.theme or "",
                framework=framework,
                verdict=verdict,
                confidence=confidence,
                quoted_evidence=quoted_evidence,
                reasoning=reasoning,
            )

    @staticmethod
    def _quote_is_verifiable(quote: str | None, source_text: str) -> bool:
        if not quote:
            return False
        norm_quote = " ".join(re.sub(r'[^\w\s]', '', quote.lower()).split())
        norm_source = " ".join(re.sub(r'[^\w\s]', '', source_text.lower()).split())

        if not norm_quote:
            return False
        if norm_quote in norm_source:
            return True

        words = norm_quote.split()
        if len(words) >= 4:
            sub_len = max(3, int(len(words) * 0.8))
            sub_quote = " ".join(words[:sub_len])
            if sub_quote in norm_source:
                return True

        return False

    def _safe_parse_json(self, text: str) -> dict:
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
        controls: list[Control],
        retriever,
        framework: str,
        top_k: int = 3,
        on_progress=None,
    ) -> tuple[list[ComplianceResult], int]:
        tasks = []
        zero_chunk_count = 0
        for control in controls:
            
            start_time = asyncio.get_event_loop().time()
            chunks = retriever.get_relevant_chunks(f"{control.name}. {control.description}", top_k=top_k)
            retrieval_time = (asyncio.get_event_loop().time() - start_time) * 1000
            self.metrics.add_time("retrieval_latency_ms", retrieval_time)
            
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
