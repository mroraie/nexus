"""Phase 1 pipeline: read input, call the model, validate, and save output."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .characters import dedupe_characters, parse_model_json, validate_characters
from .client import request_completion
from .config import load_settings
from .errors import InputError
from .files import load_prompt, read_text, write_json

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RunPaths:
    """Input, prompt, and output file locations for one run."""

    input: Path
    prompt: Path
    output: Path


def run(paths: RunPaths) -> list[dict[str, Any]]:
    """Execute the extraction pipeline and return the extracted characters."""
    settings = load_settings()

    text = read_text(paths.input)
    if len(text) > settings.max_input_chars:
        raise InputError(
            f"Input is {len(text):,} characters, above the limit of "
            f"{settings.max_input_chars:,}. Shorten the text or raise MAX_INPUT_CHARS."
        )
    logger.info("Loaded input text (%s characters).", f"{len(text):,}")

    prompt = load_prompt(paths.prompt, text)
    logger.info("Sending prompt to model %s ...", settings.model)
    raw_response = request_completion(settings, prompt)

    payload = parse_model_json(raw_response)
    characters = dedupe_characters(validate_characters(payload))

    write_json(paths.output, {"characters": characters})
    logger.info('Saved %d character(s) to "%s".', len(characters), paths.output)
    return characters
