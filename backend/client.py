"""Thin wrapper around the OpenAI-compatible chat completions API."""

from __future__ import annotations

import logging
from typing import Any

import openai
from openai import OpenAI

from .config import Settings
from .errors import ExtractionError

logger = logging.getLogger(__name__)


def build_client(settings: Settings) -> OpenAI:
    """Create an OpenAI client from validated settings."""
    return OpenAI(
        api_key=settings.api_key,
        base_url=settings.base_url,
        timeout=settings.timeout,
        max_retries=settings.max_retries,
    )


def request_completion(settings: Settings, prompt: str) -> str:
    """Send the prompt to the model and return the raw text response."""
    client = build_client(settings)
    logger.debug(
        "Using OpenAI-compatible provider %r with model %r.",
        settings.provider,
        settings.model,
    )
    request: dict[str, Any] = {
        "model": settings.model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
    }

    try:
        try:
            response = client.chat.completions.create(
                **request,
                response_format={"type": "json_object"},
            )
        except openai.BadRequestError as exc:
            # Some OpenAI-compatible providers do not support JSON mode.
            if "response_format" not in str(exc).lower():
                raise
            logger.warning(
                "Model %s does not support response_format; retrying without it.",
                settings.model,
            )
            response = client.chat.completions.create(**request)
    except openai.AuthenticationError as exc:
        raise ExtractionError(
            "API authentication failed. Check OPENAI_API_KEY."
        ) from exc
    except openai.RateLimitError as exc:
        raise ExtractionError(
            "The API rate limit or quota was reached. Try again later."
        ) from exc
    except openai.APITimeoutError as exc:
        raise ExtractionError("The API request timed out.") from exc
    except openai.APIConnectionError as exc:
        raise ExtractionError(
            "Could not connect to the API. Check your network or OPENAI_BASE_URL."
        ) from exc
    except openai.APIStatusError as exc:
        raise ExtractionError(
            f"The API returned HTTP status {exc.status_code}."
        ) from exc
    except openai.OpenAIError as exc:
        raise ExtractionError(f"OpenAI API error: {exc}") from exc

    if not response.choices:
        raise ExtractionError("The API response contained no choices.")

    content = response.choices[0].message.content
    if not content or not content.strip():
        raise ExtractionError("The model returned an empty response.")
    return content
