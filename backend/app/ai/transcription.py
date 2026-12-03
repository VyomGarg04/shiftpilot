from pathlib import Path
from typing import Any

from app.ai.client import AIInferenceError, get_nexus_client, get_nexus_model_config


def transcribe_audio_file(file_path: str) -> dict[str, Any]:
    """Transcribe a supervisor voice recording using Nexus AI speech model."""
    client = get_nexus_client()
    config = get_nexus_model_config()
    path = Path(file_path)
    if not path.is_file():
        raise AIInferenceError(f"Audio file not found at {file_path}")

    try:
        with path.open("rb") as audio_file:
            response = client.audio.transcriptions.create(
                model=config.audio_model,
                file=audio_file,
            )
        text = getattr(response, "text", None) or str(response)
        return {
            "text": text.strip(),
            "model": config.audio_model,
            "source_reference": f"Audio transcription ({path.name})",
        }
    except Exception as exc:
        raise AIInferenceError(f"Nexus AI audio transcription failed: {exc}") from exc
