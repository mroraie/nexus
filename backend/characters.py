"""Parse, validate, normalize, and de-duplicate extracted characters."""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from collections.abc import Mapping
from typing import Any

from .errors import ValidationError

logger = logging.getLogger(__name__)

ROLE_ALIASES = {
    "main": "main",
    "primary": "main",
    "protagonist": "main",
    "major": "main",
    "lead": "main",
    "secondary": "secondary",
    "supporting": "secondary",
    "minor": "secondary",
    "side": "secondary",
}

# Fold common Arabic/Persian letter variants so duplicates are matched reliably.
_CHAR_TRANSLATION = str.maketrans({"ي": "ی", "ك": "ک", "ة": "ه", "ۀ": "ه"})
_DIACRITICS = re.compile(r"[\u064b-\u065f\u0670]")
_INVISIBLE = re.compile(r"[\u200b\u200d-\u200f\u202a-\u202e\ufeff]")
_WHITESPACE = re.compile(r"\s+")

_JSON_FENCE_OPEN = re.compile(r"^```(?:json)?\s*", re.IGNORECASE)
_JSON_FENCE_CLOSE = re.compile(r"\s*```$")


def normalize_name(name: str) -> str:
    """Return a comparison key for a character name or alias.

    The key ignores case, surrounding whitespace, Arabic/Persian letter
    variants, diacritics, zero-width characters, and repeated spaces.
    """
    value = unicodedata.normalize("NFKC", name)
    value = value.translate(_CHAR_TRANSLATION)
    value = value.replace("\u200c", " ")  # ZWNJ -> space
    value = _INVISIBLE.sub("", value)
    value = _DIACRITICS.sub("", value)
    value = _WHITESPACE.sub(" ", value).strip()
    return value.casefold()


def parse_model_json(raw: str) -> dict[str, Any]:
    """Parse the model reply, accepting optional Markdown code fences.

    Some OpenAI-compatible providers wrap JSON in ```json ... ``` or add a
    sentence before the object. The parser tolerates both cases.
    """
    text = raw.strip()
    text = _JSON_FENCE_OPEN.sub("", text)
    text = _JSON_FENCE_CLOSE.sub("", text).strip()

    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise ValidationError("The model response is not valid JSON.")
        try:
            payload = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise ValidationError(
                f"The model response is not valid JSON: {exc.msg} (line {exc.lineno})."
            ) from exc

    if not isinstance(payload, dict):
        raise ValidationError("The model response must be a JSON object.")
    return payload


def _clean_role(value: Any) -> str:
    """Return a canonical role, defaulting to ``secondary`` when unknown."""
    if isinstance(value, str):
        role = ROLE_ALIASES.get(value.strip().casefold())
        if role:
            return role
    return "secondary"


def _clean_aliases(value: Any, name: str) -> list[str]:
    """Normalize the aliases list and remove aliases equal to the main name."""
    if isinstance(value, str):
        values: list[Any] = [value]
    elif isinstance(value, list):
        values = value
    else:
        return []

    seen = {normalize_name(name)}
    aliases: list[str] = []
    for item in values:
        if not isinstance(item, str):
            continue
        alias = item.strip()
        key = normalize_name(alias)
        if not key or key in seen:
            continue
        seen.add(key)
        aliases.append(alias)
    return aliases


def validate_characters(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Validate the raw payload and return clean character dictionaries.

    Invalid individual entries are skipped with a warning; a missing or
    malformed top-level ``characters`` array is a hard error.
    """
    items = payload.get("characters")
    if not isinstance(items, list):
        raise ValidationError('The response must contain a "characters" array.')

    characters: list[dict[str, Any]] = []
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            logger.warning("Skipping character #%d: expected an object.", index)
            continue

        raw_name = item.get("name")
        name = raw_name.strip() if isinstance(raw_name, str) else ""
        if not name:
            logger.warning('Skipping character #%d: missing "name".', index)
            continue

        raw_description = item.get("description")
        description = raw_description.strip() if isinstance(raw_description, str) else ""
        if not description:
            logger.warning('Character "%s" has no description.', name)

        characters.append(
            {
                "name": name,
                "role": _clean_role(item.get("role")),
                "description": description,
                "aliases": _clean_aliases(item.get("aliases"), name),
            }
        )

    return characters


def dedupe_characters(characters: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge characters whose names or aliases refer to the same entity.

    The first occurrence is kept; later duplicates enrich its role,
    description, and alias list. Input order is preserved.
    """
    merged: list[dict[str, Any]] = []
    index_by_key: dict[str, int] = {}

    for character in characters:
        aliases = character.get("aliases", [])
        keys = {normalize_name(character["name"])}
        keys.update(normalize_name(alias) for alias in aliases)
        keys.discard("")

        matched_indexes = [index_by_key[key] for key in keys if key in index_by_key]
        match_index = min(matched_indexes) if matched_indexes else None

        if match_index is None:
            match_index = len(merged)
            merged.append(character)
            target = character
        else:
            target = merged[match_index]
            if character["role"] == "main":
                target["role"] = "main"
            if len(character["description"]) > len(target["description"]):
                target["description"] = character["description"]

            combined = [*target["aliases"], character["name"], *character["aliases"]]
            target["aliases"] = _clean_aliases(combined, target["name"])

        index_by_key[normalize_name(target["name"])] = match_index
        for alias in target["aliases"]:
            key = normalize_name(alias)
            if key:
                index_by_key[key] = match_index

    if len(merged) != len(characters):
        logger.info("Merged %d duplicate character(s).", len(characters) - len(merged))
    return merged
