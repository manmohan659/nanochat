"""Runtime configuration for the chat API service."""
from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = Field(default="postgresql+asyncpg://localhost/samosachaat")

    auth_service_url: str = Field(default="http://auth:8001")
    inference_service_url: str = Field(default="http://inference:8003")
    internal_api_key: str = Field(default="")
    # Modal proxy auth, needed only when inference_service_url is a Modal endpoint
    modal_proxy_key: str = Field(default="")
    modal_proxy_secret: str = Field(default="")

    # Usage limits. 0 blocks the action, so USAGE_MESSAGES_PER_DAY_TOTAL=0 is an off switch.
    usage_messages_per_minute: int = Field(default=10, ge=0)
    usage_messages_per_day: int = Field(default=200, ge=0)
    usage_forced_searches_per_day: int = Field(default=50, ge=0)
    usage_messages_per_day_total: int = Field(default=1000, ge=0)  # all users together
    usage_concurrent_replies: int = Field(default=2, ge=0)  # per user, per replica
    usage_new_conversations_per_minute: int = Field(default=30, ge=0)

    max_request_body_bytes: int = Field(default=131072)

    # Coarse limits on the history sent to inference. The model server does the
    # exact fit, because it has the tokenizer and knows the context size.
    max_conversation_history: int = Field(default=200)
    max_token_budget: int = Field(default=8000)  # estimated tokens, not characters

    auth_cache_ttl_seconds: int = Field(default=300)
    auth_cache_max_size: int = Field(default=1024)

    inference_default_temperature: float = Field(default=0.8)
    inference_default_max_tokens: int = Field(default=2048)
    # Separate budget for <think>...</think> in thinking mode, on top of the answer's.
    inference_thinking_max_tokens: int = Field(default=4096)
    inference_default_top_k: int = Field(default=50)

    frontend_url: str = Field(default="http://localhost:3000")

    admin_email: str = Field(default="manmohan659@gmail.com")

    log_level: str = Field(default="INFO")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
