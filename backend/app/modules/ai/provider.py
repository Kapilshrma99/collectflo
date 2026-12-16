"""AI provider abstraction. Add a provider by implementing `generate` and extending `get_provider`."""

import logging
from typing import Protocol

import httpx

from app.core.config import get_settings
from app.core.errors import AppError

log = logging.getLogger("collectflow.ai")


class AIProvider(Protocol):
    model: str

    def generate(self, system: str, prompt: str, schema: dict) -> str:
        """Return the model's raw text, expected to be JSON matching `schema`."""


class GeminiProvider:
    BASE = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(self, api_key: str, model: str):
        self.api_key, self.model = api_key, model

    def generate(self, system: str, prompt: str, schema: dict) -> str:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": schema},
        }
        try:
            response = httpx.post(
                f"{self.BASE}/{self.model}:generateContent",
                json=body,
                headers={"x-goog-api-key": self.api_key},  # header, never the URL: URLs get logged
                timeout=30,
            )
            response.raise_for_status()
            parts = response.json()["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts)
        except httpx.HTTPStatusError as exc:
            log.warning("AI provider returned HTTP %s", exc.response.status_code)
        except httpx.HTTPError as exc:
            log.warning("AI provider unreachable: %s", type(exc).__name__)
        except (KeyError, IndexError, ValueError):
            log.warning("AI provider returned an unexpected payload")
        raise AppError("The AI service did not respond. Try again.", code="ai_failed", status_code=502)


def is_enabled() -> bool:
    settings = get_settings()
    return settings.ai_provider == "gemini" and bool(settings.gemini_api_key and settings.gemini_model)


def get_provider() -> AIProvider | None:
    settings = get_settings()
    return GeminiProvider(settings.gemini_api_key, settings.gemini_model) if is_enabled() else None
