"""Provider adapters and encrypted-key loading for supported chat APIs."""

from dataclasses import dataclass
import json
from typing import AsyncIterator, Protocol
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import decrypt_api_key
from app.models import AIProvider, AIProviderConfig


@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str


class AIAdapter(Protocol):
    async def list_models(self, api_key: str) -> list[str]: ...

    def stream(
        self,
        api_key: str,
        model: str,
        messages: list[ChatMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]: ...

    async def complete(
        self,
        api_key: str,
        model: str,
        messages: list[ChatMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str: ...


class OpenAICompatibleAdapter:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    async def list_models(self, api_key: str) -> list[str]:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                f"{self.base_url}/models",
                headers={"Authorization": f"Bearer {api_key}"},
            )
            response.raise_for_status()
        return sorted({item["id"] for item in response.json().get("data", []) if item.get("id")})

    async def complete(
        self,
        api_key: str,
        model: str,
        messages: list[ChatMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        payload: dict[str, object] = {
            "model": model,
            "messages": [{"role": item.role, "content": item.content} for item in messages],
        }
        if temperature is not None:
            payload["temperature"] = temperature
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json=payload,
            )
            response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]

    async def stream(
        self,
        api_key: str,
        model: str,
        messages: list[ChatMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        payload: dict[str, object] = {
            "model": model,
            "messages": [{"role": item.role, "content": item.content} for item in messages],
            "stream": True,
        }
        if temperature is not None:
            payload["temperature"] = temperature
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        async with httpx.AsyncClient(timeout=90) as client:
            async with client.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json=payload,
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    choices = chunk.get("choices", [])
                    if choices:
                        text = choices[0].get("delta", {}).get("content")
                        if text:
                            yield text


class GeminiAdapter:
    endpoint = "https://generativelanguage.googleapis.com/v1beta/models"

    async def list_models(self, api_key: str) -> list[str]:
        models: list[str] = []
        page_token: str | None = None
        async with httpx.AsyncClient(timeout=30) as client:
            while True:
                params = {"pageToken": page_token} if page_token else None
                response = await client.get(
                    self.endpoint,
                    headers={"x-goog-api-key": api_key},
                    params=params,
                )
                response.raise_for_status()
                body = response.json()
                for item in body.get("models", []):
                    if "generateContent" in item.get("supportedGenerationMethods", []):
                        models.append(item.get("name", "").removeprefix("models/"))
                page_token = body.get("nextPageToken")
                if not page_token:
                    break
        return sorted(set(filter(None, models)))

    async def complete(
        self,
        api_key: str,
        model: str,
        messages: list[ChatMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        system_messages = [item.content for item in messages if item.role == "system"]
        contents = [
            {
                "role": "model" if item.role == "assistant" else "user",
                "parts": [{"text": item.content}],
            }
            for item in messages
            if item.role != "system"
        ]
        payload: dict[str, object] = {"contents": contents}
        if system_messages:
            payload["systemInstruction"] = {"parts": [{"text": "\n".join(system_messages)}]}
        generation_config: dict[str, object] = {}
        if temperature is not None:
            generation_config["temperature"] = temperature
        if max_tokens is not None:
            generation_config["maxOutputTokens"] = max_tokens
        if generation_config:
            payload["generationConfig"] = generation_config

        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                f"{self.endpoint}/{model}:generateContent",
                headers={"x-goog-api-key": api_key},
                json=payload,
            )
            response.raise_for_status()
        parts = response.json()["candidates"][0]["content"]["parts"]
        return "".join(part.get("text", "") for part in parts)

    async def stream(
        self,
        api_key: str,
        model: str,
        messages: list[ChatMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        system_messages = [item.content for item in messages if item.role == "system"]
        contents = [
            {"role": "model" if item.role == "assistant" else "user", "parts": [{"text": item.content}]}
            for item in messages if item.role != "system"
        ]
        payload: dict[str, object] = {"contents": contents}
        if system_messages:
            payload["systemInstruction"] = {"parts": [{"text": "\n".join(system_messages)}]}
        generation_config: dict[str, object] = {}
        if temperature is not None:
            generation_config["temperature"] = temperature
        if max_tokens is not None:
            generation_config["maxOutputTokens"] = max_tokens
        if generation_config:
            payload["generationConfig"] = generation_config

        async with httpx.AsyncClient(timeout=90) as client:
            async with client.stream(
                "POST",
                f"{self.endpoint}/{model}:streamGenerateContent",
                params={"alt": "sse"},
                headers={"x-goog-api-key": api_key},
                json=payload,
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    try:
                        chunk = json.loads(line[5:].strip())
                    except json.JSONDecodeError:
                        continue
                    candidates = chunk.get("candidates", [])
                    if candidates:
                        parts = candidates[0].get("content", {}).get("parts", [])
                        for part in parts:
                            if part.get("text"):
                                yield part["text"]


class OpenRouterAdapter(OpenAICompatibleAdapter):
    async def list_models(self, api_key: str) -> list[str]:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                "https://openrouter.ai/api/v1/models",
                params={"output_modalities": "text"},
                headers={"Authorization": f"Bearer {api_key}"},
            )
            response.raise_for_status()
        return sorted({item["id"] for item in response.json().get("data", []) if item.get("id")})


ADAPTERS: dict[str, AIAdapter] = {
    "openai": OpenAICompatibleAdapter("https://api.openai.com/v1"),
    "groq": OpenAICompatibleAdapter("https://api.groq.com/openai/v1"),
    "gemini": GeminiAdapter(),
    "openrouter": OpenRouterAdapter("https://openrouter.ai/api/v1"),
}


async def generate_chat_completion(
    db: AsyncSession,
    provider_name: str,
    model: str,
    messages: list[ChatMessage],
    *,
    config_name: str = "default",
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> str:
    name = provider_name.strip().lower()
    adapter = ADAPTERS.get(name)
    if adapter is None:
        raise ValueError(f"Unsupported AI provider: {provider_name}")

    provider = await db.scalar(select(AIProvider).where(AIProvider.provider_name == name))
    if provider is None or provider.is_active is not True:
        raise ValueError(f"AI provider is unavailable: {provider_name}")
    return await adapter.complete(
        await get_active_api_key(db, provider.id, provider_name, config_name),
        model,
        messages,
        temperature,
        max_tokens,
    )


async def get_active_api_key(
    db: AsyncSession,
    provider_id: UUID,
    provider_name: str,
    config_name: str = "default",
) -> str:
    config = await db.scalar(
        select(AIProviderConfig)
        .where(
            AIProviderConfig.provider_id == provider_id,
            AIProviderConfig.config_name == config_name,
            AIProviderConfig.is_active.is_(True),
        )
        .order_by(AIProviderConfig.updated_at.desc().nullslast())
    )
    if config is None:
        raise ValueError(f"No active API key is configured for {provider_name}.")
    return decrypt_api_key(config.api_key_encrypted)


async def list_available_models(
    db: AsyncSession,
    provider_name: str,
    config_name: str = "default",
) -> list[str]:
    name = provider_name.strip().lower()
    adapter = ADAPTERS.get(name)
    if adapter is None:
        raise ValueError(f"Unsupported AI provider: {provider_name}")
    provider = await db.scalar(select(AIProvider).where(AIProvider.provider_name == name))
    if provider is None or provider.is_active is not True:
        raise ValueError(f"AI provider is unavailable: {provider_name}")
    api_key = await get_active_api_key(db, provider.id, name, config_name)
    return await adapter.list_models(api_key)


async def stream_chat_completion(
    db: AsyncSession,
    provider_name: str,
    model: str,
    messages: list[ChatMessage],
    *,
    config_name: str = "default",
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> AsyncIterator[str]:
    name = provider_name.strip().lower()
    adapter = ADAPTERS.get(name)
    if adapter is None:
        raise ValueError(f"Unsupported AI provider: {provider_name}")
    provider = await db.scalar(select(AIProvider).where(AIProvider.provider_name == name))
    if provider is None or provider.is_active is not True:
        raise ValueError(f"AI provider is unavailable: {provider_name}")
    api_key = await get_active_api_key(db, provider.id, name, config_name)
    async for chunk in adapter.stream(api_key, model, messages, temperature, max_tokens):
        yield chunk
