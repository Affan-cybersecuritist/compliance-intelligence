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

def get_llm_provider(provider_name: str | None = None, api_key: str | None = None) -> tuple[str, LLMProvider]:
    name = (provider_name or settings.LLM_PROVIDER).lower()
    if name == "anthropic":
        return name, AnthropicProvider(api_key=api_key)
    if name == "ollama":
        return name, OllamaProvider()
    raise ValueError(f"Unknown LLM provider: {name!r} (expected 'ollama' or 'anthropic')")
