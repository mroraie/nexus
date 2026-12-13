"""UTF-8 helpers for reading text files and writing JSON output."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from .errors import InputError, OutputError

logger = logging.getLogger(__name__)

ENCODING = "utf-8"
PROMPT_TEXT_PLACEHOLDER = "{{TEXT}}"


def read_text(path: Path) -> str:
    """Read a UTF-8 text file, tolerating a leading byte-order mark."""
    try:
        text = path.read_text(encoding="utf-8-sig").strip()
    except FileNotFoundError as exc:
        raise InputError(f'File "{path}" was not found.') from exc
    except UnicodeDecodeError as exc:
        raise InputError(f'File "{path}" is not valid UTF-8.') from exc
    except OSError as exc:
        raise InputError(f'Could not read "{path}": {exc}') from exc

    if not text:
        raise InputError(f'File "{path}" is empty.')
    return text


def load_prompt(path: Path, text: str) -> str:
    """Load the prompt template and insert the input text.

    The template may use the ``{{TEXT}}`` placeholder. If the placeholder is
    missing, the text is appended at the end with a short separator.
    """
    template = read_text(path)
    if PROMPT_TEXT_PLACEHOLDER in template:
        return template.replace(PROMPT_TEXT_PLACEHOLDER, text)

    logger.warning(
        'Prompt file "%s" has no %s placeholder; appending the text at the end.',
        path,
        PROMPT_TEXT_PLACEHOLDER,
    )
    return f"{template}\n\n--- INPUT TEXT ---\n{text}"


def write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write readable UTF-8 JSON, preserving non-Latin characters."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding=ENCODING,
        )
    except OSError as exc:
        raise OutputError(f'Could not write "{path}": {exc}') from exc
