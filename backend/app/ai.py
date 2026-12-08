"""The one place that talks to an AI model: Claude, or Google Gemini as a free alternative.

AI is optional: with neither ANTHROPIC_API_KEY nor GEMINI_API_KEY in .env, the app still works
(Ask Copilot answers from simple rules, warning-light photo reading is switched off).
When both are set, Claude is used.
"""
import anthropic
import httpx

from app import config

_client = None


class AiError(Exception):
    """The AI couldn't answer (network, limits, refusal). Callers fall back."""


def provider() -> str | None:
    """'claude', 'gemini' or None (no key set)."""
    if config.ANTHROPIC_API_KEY:
        return "claude"
    if config.GEMINI_API_KEY:
        return "gemini"
    return None


def available() -> bool:
    return provider() is not None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY, timeout=30.0, max_retries=1)
    return _client


def ask_json(content, schema: dict, system: str | None = None, max_tokens: int = 2000) -> str:
    """One request whose answer must match `schema`. Returns the JSON text.
    `content` is a string, or a list of Claude-style blocks (text and base64 images)."""
    if provider() == "gemini":
        return _gemini_json(content, schema, system, max_tokens)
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


GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def _gemini_parts(content) -> list[dict]:
    """Claude-style content -> Gemini 'parts'."""
    if isinstance(content, str):
        return [{"text": content}]
    parts = []
    for block in content:
        if block["type"] == "text":
            parts.append({"text": block["text"]})
        elif block["type"] == "image":
            src = block["source"]
            parts.append({"inline_data": {"mime_type": src["media_type"], "data": src["data"]}})
    return parts


def _gemini_json(content, schema: dict, system: str | None, max_tokens: int) -> str:
    body = {
        "contents": [{"role": "user", "parts": _gemini_parts(content)}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": schema,
            # Newer Gemini models "think" first, and that counts against this limit,
            # so leave plenty of room or the JSON answer gets cut off (MAX_TOKENS).
            "maxOutputTokens": max(max_tokens, 8192),
        },
    }
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    try:
        r = httpx.post(GEMINI_URL.format(model=config.GEMINI_MODEL), json=body,
                       headers={"x-goog-api-key": config.GEMINI_API_KEY}, timeout=30.0)
    except httpx.HTTPError as e:
        raise AiError("Can't reach the Gemini API") from e
    if r.status_code != 200:
        raise AiError(f"Gemini API error {r.status_code}")
    try:
        candidate = r.json()["candidates"][0]
        if candidate.get("finishReason") not in (None, "STOP"):
            raise AiError(f"Gemini stopped: {candidate['finishReason']}")
        text = "".join(p.get("text", "") for p in candidate["content"]["parts"]).strip()
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise AiError("Gemini gave no answer") from e
    if not text:
        raise AiError("Empty answer")
    return text
