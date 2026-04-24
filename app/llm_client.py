from __future__ import annotations

from urllib.parse import urljoin

import httpx

from app.config import Settings


class LLMClientError(Exception):
    def __init__(self, code: str, message: str, detail: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail


class LLMClient:
    """OpenAI-compatible LLM client."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        if not self.settings.llm_base_url:
            raise LLMClientError(
                code="LLM_CONFIG_ERROR",
                message="LLM 配置缺失",
                detail="LLM_BASE_URL 未配置",
            )
        if not self.settings.llm_model:
            raise LLMClientError(
                code="LLM_CONFIG_ERROR",
                message="LLM 配置缺失",
                detail="LLM_MODEL 未配置",
            )

        endpoint = urljoin(self.settings.llm_base_url.rstrip("/") + "/", "chat/completions")
        payload = {
            "model": self.settings.llm_model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self.settings.llm_api_key}",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=self.settings.llm_timeout) as client:
                response = await client.post(endpoint, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise LLMClientError(
                code="LLM_TIMEOUT",
                message="LLM 请求超时",
                detail=str(exc),
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMClientError(
                code="LLM_NETWORK_ERROR",
                message="LLM 网络请求失败",
                detail=str(exc),
            ) from exc

        if response.status_code >= 400:
            detail = response.text.strip()
            raise LLMClientError(
                code="LLM_HTTP_ERROR",
                message="LLM 返回错误响应",
                detail=f"status={response.status_code}, body={detail}",
            )

        try:
            body = response.json()
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise LLMClientError(
                code="LLM_BAD_RESPONSE",
                message="LLM 响应格式不符合预期",
                detail=str(exc),
            ) from exc

        if not isinstance(content, str) or not content.strip():
            raise LLMClientError(
                code="LLM_BAD_RESPONSE",
                message="LLM 响应为空",
                detail="choices[0].message.content 为空",
            )
        return content.strip()

