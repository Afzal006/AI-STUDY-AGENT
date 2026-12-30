from __future__ import annotations

import json
from typing import Any

from app.core.config import get_settings


class GeminiNotConfiguredError(RuntimeError):
    pass


class GeminiServiceError(RuntimeError):
    pass


class GeminiClient:
    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def is_configured(self) -> bool:
        return bool(self.settings.gemini_api_key)

    @property
    def model_name(self) -> str:
        return self.settings.gemini_model

    def _client(self):
        if not self.is_configured:
            raise GeminiNotConfiguredError("Gemini API key is not configured")
        try:
            from google import genai
            return genai.Client(api_key=self.settings.gemini_api_key)
        except Exception as exc:
            raise GeminiServiceError("Gemini client could not be initialized") from exc

    def generate_text(self, prompt: str, system_instruction: str | None = None, temperature: float = 0.5) -> str:
        client = self._client()
        try:
            response = client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config={"system_instruction": system_instruction, "temperature": temperature}
                if system_instruction
                else {"temperature": temperature},
            )
            return response.text or ""
        except GeminiNotConfiguredError:
            raise
        except Exception as exc:
            raise GeminiServiceError("Gemini text generation failed") from exc

    def generate_json(self, prompt: str, temperature: float = 0.4) -> Any:
        text = self.generate_text(prompt, temperature=temperature)
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise GeminiServiceError("Gemini returned invalid JSON") from exc


gemini_client = GeminiClient()

