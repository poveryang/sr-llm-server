import os
from functools import lru_cache

from pydantic import BaseModel, Field


def _get_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _get_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


class Settings(BaseModel):
    service_name: str = "sr-llm-planner"
    plan_version: str = "v1"
    service_port: int = Field(default_factory=lambda: _get_int("SERVICE_PORT", 9000))
    log_level: str = Field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))
    api_token: str = Field(default_factory=lambda: os.getenv("API_TOKEN", ""))
    llm_base_url: str = Field(default_factory=lambda: os.getenv("LLM_BASE_URL", ""))
    llm_api_key: str = Field(default_factory=lambda: os.getenv("LLM_API_KEY", ""))
    llm_model: str = Field(default_factory=lambda: os.getenv("LLM_MODEL", ""))
    llm_timeout: float = Field(default_factory=lambda: _get_float("LLM_TIMEOUT", 30.0))


@lru_cache
def get_settings() -> Settings:
    return Settings()

