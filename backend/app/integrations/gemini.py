"""Server-owned Gemini model adapter."""

from google import genai
from google.genai import types
from dataclasses import dataclass
from typing import AsyncIterator

from app.core.config import settings


class ModelUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class GenerationResult:
    text: str
    input_tokens: int | None
    output_tokens: int | None


class GeminiProvider:
    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or settings.gemini_api_key

    async def generate_response(self, system_prompt: str, user_prompt: str, temperature: float = 0.7) -> GenerationResult:
        if not self.api_key:
            raise ModelUnavailable("GEMINI_API_KEY is not configured on the backend")
        client = genai.Client(api_key=self.api_key)
        try:
            response = await client.aio.models.generate_content(
                model=settings.gemini_model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=temperature,
                ),
            )
            if not response.text:
                raise ModelUnavailable("Gemini returned no text")
            usage = response.usage_metadata
            return GenerationResult(
                text=response.text,
                input_tokens=getattr(usage, "prompt_token_count", None),
                output_tokens=getattr(usage, "candidates_token_count", None),
            )
        finally:
            await client.aio.aclose()

    async def stream_response(self, system_prompt: str, user_prompt: str,
                              temperature: float = 0.7) -> AsyncIterator[GenerationResult]:
        if not self.api_key:
            raise ModelUnavailable("GEMINI_API_KEY is not configured on the backend")
        client = genai.Client(api_key=self.api_key)
        try:
            stream = await client.aio.models.generate_content_stream(
                model=settings.gemini_model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt, temperature=temperature,
                ),
            )
            async for chunk in stream:
                usage = chunk.usage_metadata
                yield GenerationResult(
                    chunk.text or "",
                    getattr(usage, "prompt_token_count", None),
                    getattr(usage, "candidates_token_count", None),
                )
        finally:
            await client.aio.aclose()

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not self.api_key:
            raise ModelUnavailable("GEMINI_API_KEY is not configured on the backend")
        client = genai.Client(api_key=self.api_key)
        try:
            response = await client.aio.models.embed_content(
                model=settings.gemini_embedding_model,
                contents=texts,
                config=types.EmbedContentConfig(output_dimensionality=768),
            )
            return [embedding.values for embedding in response.embeddings]
        finally:
            await client.aio.aclose()
