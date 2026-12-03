from __future__ import annotations

from typing import Any

import httpx

from git_contribution_analyzer.adapters.llm.base import JsonHttpProvider
from git_contribution_analyzer.application.ports.llm import LlmTask


class GeminiProvider(JsonHttpProvider):
    """原生 Google Gemini REST API Provider(密钥仅走 x-goog-api-key 请求头, 绝不拼入 URL)."""

    provider_id = "gemini"

    def __init__(
        self,
        *,
        model: str,
        base_url: str,
        api_key: str,
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        super().__init__(
            model=model,
            base_url=base_url,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
            transport=transport,
        )
        self._api_key = api_key

    def _request(self, task: LlmTask) -> dict[str, Any]:
        return {
            "url": f"{self.base_url}/v1beta/models/{self.model}:generateContent",
            "headers": {
                "x-goog-api-key": self._api_key,
            },
            "json": {
                "systemInstruction": {
                    "parts": [{"text": task.system_prompt}],
                },
                "contents": [
                    {
                        "role": "user",
                        "parts": [{"text": task.user_prompt}],
                    }
                ],
                "generationConfig": {
                    "responseMimeType": "application/json",
                },
            },
        }

    def _health_request(self) -> dict[str, Any]:
        return {
            "url": f"{self.base_url}/v1beta/models",
            "headers": {"x-goog-api-key": self._api_key},
        }

    def _extract_text(self, payload: dict[str, Any]) -> str:
        candidates = payload.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            raise ValueError("Gemini response did not include candidates")
        content = candidates[0].get("content")
        parts = content.get("parts") if isinstance(content, dict) else None
        if not isinstance(parts, list) or not parts:
            raise ValueError("Gemini response did not include text parts")
        return "".join(str(part.get("text", "")) for part in parts if isinstance(part, dict))
