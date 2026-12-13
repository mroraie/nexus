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

TRAIT_CATEGORY_ALIASES = {
    "personality": "personality",
    "personality trait": "personality",
    "personality traits": "personality",
    "character trait": "personality",
    "character traits": "personality",
    "characteristic": "personality",
    "trait": "personality",
    "appearance": "appearance",
    "physical appearance": "appearance",
    "looks": "appearance",
    "age": "age",
    "gender": "gender",
    "sex": "gender",
    "occupation": "occupation",
    "job": "occupation",
    "profession": "occupation",
    "ability": "ability",
    "abilities": "ability",
    "skill": "ability",
    "skills": "ability",
    "power": "ability",
    "powers": "ability",
    "talent": "ability",
    "talents": "ability",
    "relationship": "relationship",
    "relationships": "relationship",
    "relation": "relationship",
    "relations": "relationship",
    "family": "relationship",
    "other": "other",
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


def _trait_key(trait: Mapping[str, str]) -> tuple[str, str]:
    """Return the category/value identity used to deduplicate traits."""
    return trait["category"], normalize_name(trait["value"])


def _clean_trait_category(value: Any) -> str:
    """Map a model-provided category to the canonical English category."""
    if not isinstance(value, str):
        return "other"
    key = value.strip().casefold().replace("_", " ").replace("-", " ")
    key = _WHITESPACE.sub(" ", key).strip()
    return TRAIT_CATEGORY_ALIASES.get(key, "other")


def _clean_trait_value(value: Any) -> str:
    """Return a non-empty trait value, accepting numbers for fields such as age."""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return ""


def _clean_trait_evidence(value: Any) -> str:
    """Return a short evidence quote, or an empty string when absent."""
    if isinstance(value, str):
        return value.strip()
    return ""


def _clean_traits(value: Any) -> list[dict[str, str]]:
    """Validate, normalize, and deduplicate a character's traits.

    Traits without a value and a textual evidence quote are skipped. Evidence
    is never invented by this layer.
    """
    if not isinstance(value, list):
        return []

    traits: list[dict[str, str]] = []
    index_by_key: dict[tuple[str, str], int] = {}

    for index, item in enumerate(value, start=1):
        if not isinstance(item, dict):
            logger.warning("Skipping trait #%d: expected an object.", index)
            continue

        trait = {
            "category": _clean_trait_category(item.get("category")),
            "value": _clean_trait_value(item.get("value")),
            "evidence": _clean_trait_evidence(item.get("evidence")),
        }
        if not trait["value"] or not trait["evidence"]:
            logger.warning(
                "Skipping trait #%d: both value and evidence are required.",
                index,
            )
            continue

        key = _trait_key(trait)
        if key in index_by_key:
            existing = traits[index_by_key[key]]
            if len(trait["evidence"]) > len(existing["evidence"]):
                existing["evidence"] = trait["evidence"]
            continue

        index_by_key[key] = len(traits)
        traits.append(trait)

    return traits


def _merge_traits(
    primary: list[dict[str, str]],
    secondary: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Merge trait lists while preserving order and the strongest evidence."""
    merged: list[dict[str, str]] = []
    index_by_key: dict[tuple[str, str], int] = {}

    for trait in [*primary, *secondary]:
        key = _trait_key(trait)
        existing_index = index_by_key.get(key)
        if existing_index is not None:
            existing = merged[existing_index]
            if len(trait["evidence"]) > len(existing["evidence"]):
                existing["evidence"] = trait["evidence"]
            continue
        index_by_key[key] = len(merged)
        merged.append(trait)

    return merged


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
                "traits": _clean_traits(item.get("traits")),
            }
        )

    return characters


def dedupe_characters(characters: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge characters whose names or aliases refer to the same entity.

    The first occurrence is kept; later duplicates enrich its role,
    description, aliases, and traits. Input order is preserved.
    """
    merged: list[dict[str, Any]] = []
    index_by_key: dict[str, int] = {}

    for character in characters:
        character.setdefault("traits", [])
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
            target["traits"] = _merge_traits(
                target.get("traits", []),
                character.get("traits", []),
            )

        index_by_key[normalize_name(target["name"])] = match_index
        for alias in target["aliases"]:
            key = normalize_name(alias)
            if key:
                index_by_key[key] = match_index

    if len(merged) != len(characters):
        logger.info("Merged %d duplicate character(s).", len(characters) - len(merged))
    return merged


def _mentions_name(value: str, name: str) -> bool:
    """Return whether ``value`` contains ``name`` as a whole word or phrase."""
    if not name:
        return False
    return re.search(rf"(?<!\w){re.escape(name)}(?!\w)", value) is not None


def link_relationship_traits(
    characters: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Drop relationship traits that do not name another extracted character.

    The model is instructed to reference known characters by name. This layer
    enforces that contract on a best-effort basis so the API never emits
    relationships to people who are absent from the result.
    """
    known_names: set[str] = set()
    for character in characters:
        known_names.add(normalize_name(character["name"]))
        known_names.update(
            normalize_name(alias) for alias in character.get("aliases", [])
        )
    known_names.discard("")

    for character in characters:
        own_names = {normalize_name(character["name"])}
        own_names.update(
            normalize_name(alias) for alias in character.get("aliases", [])
        )
        other_names = known_names - own_names

        kept: list[dict[str, str]] = []
        for trait in character.get("traits", []):
            if trait["category"] != "relationship":
                kept.append(trait)
                continue

            value_key = normalize_name(trait["value"])
            if any(_mentions_name(value_key, name) for name in other_names):
                kept.append(trait)
            else:
                logger.info(
                    'Dropped relationship trait without a known character: "%s".',
                    trait["value"],
                )
        character["traits"] = kept

    return characters
