import json
import logging

from app.ai.client import AIConfigurationError, get_nexus_client, get_nexus_model_config

logger = logging.getLogger(__name__)


def compute_semantic_similarity(text_a: str, text_b: str) -> float | None:
    """Optionally score semantic similarity [0.0, 1.0] via Nexus AI.

    Returns None if Nexus AI is not configured or unavailable so deterministic
    matching continues uninterrupted.
    """
    try:
        client = get_nexus_client()
        config = get_nexus_model_config()
    except AIConfigurationError:
        return None

    prompt = (
        "Compare these two manufacturing incident reports and return JSON "
        '{"similarity": <float 0.0 to 1.0>} indicating whether they describe '
        "the same underlying operational issue.\n\n"
        f"Report A: {text_a[:600]}\n\nReport B: {text_b[:600]}"
    )

    try:
        response = client.chat.completions.create(
            model=config.chat_model,
            messages=[
                {
                    "role": "system",
                    "content": "You are a similarity scorer. Return valid JSON only: {\"similarity\": float}.",
                },
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.0,
        )
        raw = response.choices[0].message.content or "{}"
        val = float(json.loads(raw).get("similarity", 0.0))
        return max(0.0, min(1.0, val))
    except Exception as exc:
        logger.warning("Nexus AI semantic similarity fallback to deterministic: %s", exc)
        return None
