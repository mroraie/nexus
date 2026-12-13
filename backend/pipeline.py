"""Phase 1 pipeline: read input, call the model, validate, and save output."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .characters import (
    dedupe_characters,
    link_relationship_traits,
    parse_model_json,
    validate_characters,
)
from .client import request_completion
from .config import PROJECT_ROOT, Settings, load_settings
from .errors import InputError
from .files import load_prompt, read_text, write_json

logger = logging.getLogger(__name__)

DEFAULT_PROMPT_PATH = PROJECT_ROOT / "prompt.txt"


@dataclass(frozen=True)
class RunPaths:
    """Input, prompt, and output file locations for one run."""

    input: Path
    prompt: Path
    output: Path


def extract_from_text(
    text: str,
    prompt_path: Path = DEFAULT_PROMPT_PATH,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """Extract characters from raw text without touching input or output files.

    This is the reusable application service for both the CLI and the HTTP API.
    """
    if not text.strip():
        raise InputError("Input text is empty.")

    settings = settings or load_settings()
    if len(text) > settings.max_input_chars:
        raise InputError(
            f"Input is {len(text):,} characters, above the limit of "
            f"{settings.max_input_chars:,}. Shorten the text or raise MAX_INPUT_CHARS."
        )

    logger.info(
        "Analyzing %s characters with model %s ...",
        f"{len(text):,}",
        settings.model,
    )
    prompt = load_prompt(prompt_path, text)
    raw_response = request_completion(settings, prompt)
    payload = parse_model_json(raw_response)
    characters = dedupe_characters(validate_characters(payload))
    characters = link_relationship_traits(characters)
    logger.info("Extracted %d character(s).", len(characters))
    return characters


def run(paths: RunPaths) -> list[dict[str, Any]]:
    """Execute the file-based extraction pipeline for the CLI."""
    text = read_text(paths.input)
    logger.info("Loaded input text (%s characters).", f"{len(text):,}")

    characters = extract_from_text(text, prompt_path=paths.prompt)

    write_json(paths.output, {"characters": characters})
    logger.info('Saved %d character(s) to "%s".', len(characters), paths.output)
    return characters
