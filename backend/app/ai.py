"""The one place that talks to Claude.

Claude is optional: without ANTHROPIC_API_KEY in .env, the app still works
(Ask Copilot answers from simple rules, warning-light photo reading is switched off).
"""
import anthropic

from app import config

_client = None


class AiError(Exception):
    """Claude couldn't answer (network, limits, refusal). Callers fall back."""


def available() -> bool:
    return bool(config.ANTHROPIC_API_KEY)


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY, timeout=30.0, max_retries=1)
    return _client


def ask_json(content, schema: dict, system: str | None = None, max_tokens: int = 2000) -> str:
    """One request whose answer must match `schema`. Returns the JSON text."""
    kwargs = dict(
        model=config.AI_MODEL,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": content}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
        # If the model declines, the API retries on a fallback model in the same call.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if system:
        kwargs["system"] = system
    try:
        response = _get_client().beta.messages.create(**kwargs)
    except anthropic.APIStatusError as e:
        raise AiError(f"Claude API error {e.status_code}") from e
    except anthropic.APIConnectionError as e:
        raise AiError("Can't reach the Claude API") from e
    if response.stop_reason in ("refusal", "max_tokens"):
        raise AiError(f"Claude stopped: {response.stop_reason}")
    text = next((b.text for b in response.content if b.type == "text"), None)
    if not text:
        raise AiError("Empty answer")
    return text
