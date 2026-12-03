from dataclasses import dataclass

from openai import OpenAI

from app.core.config import get_settings


class AIConfigurationError(RuntimeError):
    """Raised when Nexus AI Platform credentials or configuration are missing."""


class AIInferenceError(RuntimeError):
    """Raised when Nexus AI Platform inference fails."""


@dataclass(frozen=True)
class NexusModelConfig:
    """Configurable Nexus AI model identifiers."""

    base_url: str
    chat_model: str
    vision_model: str
    audio_model: str


def get_nexus_model_config() -> NexusModelConfig:
    """Return active Nexus AI model configuration from environment settings."""
    settings = get_settings()
    return NexusModelConfig(
        base_url=settings.NEXUS_BASE_URL,
        chat_model=settings.NEXUS_CHAT_MODEL,
        vision_model=settings.NEXUS_VISION_MODEL,
        audio_model=settings.NEXUS_AUDIO_MODEL,
    )


def get_nexus_client() -> OpenAI:
    """Create an OpenAI-compatible client configured exclusively for Nexus AI Platform."""
    settings = get_settings()
    if not settings.NEXUS_API_KEY or settings.NEXUS_API_KEY == "your-nexus-api-key-here":
        raise AIConfigurationError(
            "NEXUS_API_KEY is not configured. Set NEXUS_API_KEY in backend/.env to use Nexus AI."
        )
    return OpenAI(
        api_key=settings.NEXUS_API_KEY,
        base_url=settings.NEXUS_BASE_URL,
    )


def list_nexus_models() -> list[dict[str, str]]:
    """Query Nexus AI /v1/models to verify available model names and modalities."""
    client = get_nexus_client()
    try:
        response = client.models.list()
        return [
            {
                "id": getattr(m, "id", ""),
                "owned_by": getattr(m, "owned_by", ""),
            }
            for m in getattr(response, "data", [])
        ]
    except Exception as exc:
        raise AIInferenceError(f"Failed to list Nexus AI models: {exc}") from exc
