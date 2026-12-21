import asyncio
import httpx
import anthropic
import ollama

from app.core.config import settings
from app.core.exceptions import ProviderUnavailableError
from app.core.logger import logger

_SEMAPHORE = asyncio.Semaphore(settings.CONCURRENCY_LIMIT)

class LLMProvider:
    async def complete(self, system: str, user: str) -> str:
        raise NotImplementedError

class AnthropicProvider(LLMProvider):
    def __init__(self, api_key: str | None = None):
        resolved_key = api_key or settings.ANTHROPIC_API_KEY
        if not resolved_key:
            raise ProviderUnavailableError(
                "Anthropic API key is missing. Set ANTHROPIC_API_KEY to use provider=anthropic."
            )
        self.client = anthropic.AsyncAnthropic(api_key=resolved_key)
        self.model = settings.ANTHROPIC_MODEL

    async def complete(self, system: str, user: str) -> str:
        try:
            logger.debug(f"Calling Anthropic API with model {self.model}")
            response = await self.client.messages.create(
                model=self.model,
                max_tokens=200,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            return response.content[0].text.strip()
        except anthropic.AuthenticationError as e:
            raise ProviderUnavailableError("Anthropic API key is missing or invalid.") from e
        except anthropic.APIStatusError as e:
            raise ProviderUnavailableError(f"Anthropic API returned an error: {e}") from e
        except anthropic.APIConnectionError as e:
            raise ProviderUnavailableError(f"Could not reach the Anthropic API: {e}") from e

class OllamaProvider(LLMProvider):
    def __init__(self, model: str | None = None):
        self.model = model or settings.OLLAMA_MODEL
        self.client = ollama.AsyncClient()

    async def complete(self, system: str, user: str) -> str:
        try:
            logger.debug(f"Calling local Ollama with model {self.model}")
            response = await self.client.chat(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                format="json",
                options={"num_predict": 128, "temperature": 0.0, "seed": 42, "num_thread": 4},
            )
            return response["message"]["content"].strip()
        except httpx.TransportError as e:
            raise ProviderUnavailableError(
                f"Can't reach Ollama ({e}). Make sure it's running (`ollama serve`) "
                f"and that the model '{self.model}' is pulled (`ollama pull {self.model}`)."
            ) from e
        except ollama.ResponseError as e:
            raise ProviderUnavailableError(
                f"Ollama returned an error: {e}. Is the model '{self.model}' pulled?"
            ) from e

class GroqProvider(LLMProvider):
    """Groq's OpenAI-compatible endpoint: hosted open models, free tier, no extra dependency."""
    URL = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(self, api_key: str | None = None):
        self.key = api_key or settings.GROQ_API_KEY
        if not self.key:
            raise ProviderUnavailableError("Groq API key is missing. Set GROQ_API_KEY to use provider=groq.")
        self.model = settings.GROQ_MODEL

    async def complete(self, system: str, user: str) -> str:
        body = {"model": self.model, "temperature": 0, "max_tokens": 1200,  # reasoning models spend part of this thinking
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if "gpt-oss" in self.model:
            body["reasoning_effort"] = "low"
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                for attempt in range(5):
                    try:
                        r = await client.post(self.URL, json=body, headers={"Authorization": f"Bearer {self.key}"})
                    except httpx.TransportError:  # flaky connection: back off and retry
                        if attempt == 4:
                            raise
                        await asyncio.sleep(2 ** attempt)
                        continue
                    if r.status_code != 429:  # free tier rate limit: wait as told, then retry
                        break
                    await asyncio.sleep(min(float(r.headers.get("retry-after", 2 ** attempt)), 20))
            if r.status_code in (401, 403):
                raise ProviderUnavailableError("Groq API key is invalid.")
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"].strip()
        except httpx.HTTPError as e:
            raise ProviderUnavailableError(f"Could not get a response from Groq: {type(e).__name__}: {e}") from e


def get_llm_provider(provider_name: str | None = None, api_key: str | None = None) -> tuple[str, LLMProvider]:
    name = (provider_name or settings.LLM_PROVIDER).lower()
    if name == "anthropic":
        return name, AnthropicProvider(api_key=api_key)
    if name == "ollama":
        return name, OllamaProvider()
    if name == "groq":
        return name, GroqProvider(api_key=api_key)
    raise ValueError(f"Unknown LLM provider: {name!r} (expected 'ollama', 'anthropic' or 'groq')")
