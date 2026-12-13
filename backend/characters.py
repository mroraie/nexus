"""Parse, validate, normalize, and de-duplicate extracted characters."""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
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

_NAME_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)
_POSSESSIVE_SUFFIX = re.compile(r"['’]s\b", re.IGNORECASE)

_TITLE_PHRASES = (
    ("حضرت", "آیت", "الله"),
    ("آیت", "الله"),
)

_TITLE_WORDS = frozenset(
    {
        "mr",
        "mrs",
        "ms",
        "miss",
        "mister",
        "dr",
        "doctor",
        "prof",
        "professor",
        "sir",
        "madam",
        "lady",
        "lord",
        "master",
        "mistress",
        "captain",
        "capt",
        "colonel",
        "col",
        "general",
        "gen",
        "sergeant",
        "sgt",
        "officer",
        "father",
        "sister",
        "brother",
        "aunt",
        "uncle",
        "آقا",
        "آقای",
        "خانم",
        "خانوم",
        "دکتر",
        "دکتور",
        "پروفسور",
        "استاد",
        "مهندس",
        "جناب",
        "سرکار",
        "حاج",
        "حاجی",
        "حاجیه",
        "شیخ",
        "ملا",
        "سید",
        "سیده",
        "میرزا",
        "آیت",
        "الله",
        "حضرت",
        "شاهزاده",
        "شهبانو",
        "ملکه",
        "پادشاه",
        "امپراتور",
    }
)

_MALE_WORDS = frozenset(
    {
        "male",
        "man",
        "boy",
        "masculine",
        "he",
        "him",
        "his",
        "himself",
        "father",
        "brother",
        "son",
        "husband",
        "uncle",
        "nephew",
        "grandfather",
        "grandson",
        "mr",
        "mister",
        "sir",
        "master",
        "lord",
        "king",
        "prince",
        "emperor",
        "مرد",
        "پسر",
        "مذکر",
        "برادر",
        "پدر",
        "شوهر",
        "عمو",
        "دایی",
        "پدربزرگ",
        "آقا",
        "آقای",
        "جناب",
        "حاج",
        "حاجی",
        "شاه",
        "پادشاه",
        "امپراتور",
        "امیر",
    }
)

_FEMALE_WORDS = frozenset(
    {
        "female",
        "woman",
        "girl",
        "feminine",
        "she",
        "her",
        "hers",
        "herself",
        "mother",
        "sister",
        "daughter",
        "wife",
        "aunt",
        "niece",
        "grandmother",
        "granddaughter",
        "mrs",
        "ms",
        "miss",
        "madam",
        "lady",
        "mistress",
        "queen",
        "princess",
        "empress",
        "زن",
        "دختر",
        "مونث",
        "خواهر",
        "مادر",
        "خاله",
        "عمه",
        "مادربزرگ",
        "خانم",
        "خانوم",
        "سرکار",
        "حاجیه",
        "ملکه",
        "شهبانو",
    }
)

_GENERIC_NAME_WORDS = (
    frozenset(
        {
            "the",
            "a",
            "an",
            "he",
            "she",
            "they",
            "him",
            "her",
            "his",
            "hers",
            "them",
            "their",
            "theirs",
            "i",
            "me",
            "my",
            "mine",
            "we",
            "us",
            "our",
            "ours",
            "you",
            "your",
            "yours",
            "it",
            "its",
            "himself",
            "herself",
            "themselves",
            "man",
            "woman",
            "boy",
            "girl",
            "person",
            "people",
            "brother",
            "sister",
            "mother",
            "father",
            "son",
            "daughter",
            "wife",
            "husband",
            "child",
            "children",
            "grandfather",
            "grandmother",
            "grandson",
            "granddaughter",
            "uncle",
            "aunt",
            "nephew",
            "niece",
            "cousin",
            "friend",
            "fiance",
            "fiancee",
            "boyfriend",
            "girlfriend",
            "partner",
            "servant",
            "maid",
            "old",
            "young",
            "elderly",
            "elder",
            "little",
            "stranger",
            "missing",
            "late",
            "dead",
            "deceased",
            "unknown",
            "mysterious",
            "named",
            "called",
            "name",
            "او",
            "وی",
            "ايشان",
            "آنها",
            "آنان",
            "خود",
            "خویش",
            "من",
            "ما",
            "تو",
            "شما",
            "این",
            "آن",
            "هم",
            "را",
            "که",
            "و",
            "برادر",
            "خواهر",
            "مادر",
            "پدر",
            "پسر",
            "دختر",
            "همسر",
            "شوهر",
            "زن",
            "مرد",
            "بچه",
            "فرزند",
            "نوه",
            "عمو",
            "خاله",
            "دایی",
            "عمه",
            "پدربزرگ",
            "مادربزرگ",
            "جد",
            "جده",
            "برادرزاده",
            "خواهرزاده",
            "پسرعمو",
            "دخترعمو",
            "پسرخاله",
            "دخترخاله",
            "پسردایی",
            "دختردایی",
            "پسرعمه",
            "دخترعمه",
            "نامزد",
            "خدمتکار",
            "کنیز",
            "پادشاه",
            "ملکه",
            "شاهزاده",
            "شهبانو",
            "غریبه",
            "گمشده",
            "مرده",
            "مرحوم",
            "ناشناس",
            "معمایی",
        }
    )
    | _TITLE_WORDS
)


@dataclass(frozen=True)
class _NameProfile:
    """Tokenized name variants and merge hints for one character."""

    forms: frozenset[frozenset[str]]
    tokens: frozenset[str]
    titles: frozenset[str]
    gender: str | None


@dataclass(frozen=True)
class _CharacterCluster:
    """Characters that have been resolved to the same person."""

    members: tuple[dict[str, Any], ...]
    profile: _NameProfile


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


def _raw_name_tokens(value: str) -> tuple[str, ...]:
    """Split a normalized name into word tokens before any cleanup."""
    return tuple(_NAME_TOKEN.findall(_POSSESSIVE_SUFFIX.sub("", value)))


def _clean_name_tokens(value: str) -> tuple[str, ...]:
    """Return matching tokens after removing titles and generic references."""
    tokens = list(_raw_name_tokens(value))
    if not tokens:
        return ()

    changed = True
    while changed:
        changed = False
        for phrase in _TITLE_PHRASES:
            width = len(phrase)
            if len(tokens) > width and tuple(tokens[:width]) == phrase:
                tokens = tokens[width:]
                changed = True
                break

    while len(tokens) > 1 and tokens[0] in _TITLE_WORDS:
        tokens = tokens[1:]

    return tuple(
        token
        for token in tokens
        if token not in _GENERIC_NAME_WORDS and token not in _TITLE_WORDS
    )


def _extract_titles(tokens: tuple[str, ...]) -> frozenset[str]:
    """Return the title tokens present in a raw name form."""
    return frozenset(token for token in tokens if token in _TITLE_WORDS)


def _gender_from_tokens(tokens: set[str]) -> str | None:
    """Infer a gender only when all explicit name/title cues agree."""
    hints = set()
    for token in tokens:
        if token in _MALE_WORDS:
            hints.add("male")
        if token in _FEMALE_WORDS:
            hints.add("female")
    return next(iter(hints)) if len(hints) == 1 else None


def _gender_from_traits(traits: list[dict[str, str]]) -> str | None:
    """Infer gender from explicit ``gender`` traits, if they agree."""
    hints = set()
    for trait in traits:
        if trait.get("category") != "gender":
            continue
        tokens = set(_raw_name_tokens(normalize_name(trait.get("value", ""))))
        if tokens & _MALE_WORDS:
            hints.add("male")
        if tokens & _FEMALE_WORDS:
            hints.add("female")
    return next(iter(hints)) if len(hints) == 1 else None


def _character_gender(character: Mapping[str, Any]) -> str | None:
    """Combine name/title and trait-based gender hints conservatively."""
    raw_tokens: set[str] = set()
    forms = [character.get("name", ""), *character.get("aliases", [])]
    for form in forms:
        if isinstance(form, str):
            raw_tokens.update(_raw_name_tokens(normalize_name(form)))

    title_gender = _gender_from_tokens(raw_tokens)
    trait_gender = _gender_from_traits(character.get("traits", []))
    if title_gender and trait_gender and title_gender != trait_gender:
        return None
    return title_gender or trait_gender


def _build_name_profile(character: Mapping[str, Any]) -> _NameProfile:
    """Build matchable name forms and precision hints for a character."""
    forms: set[frozenset[str]] = set()
    all_tokens: set[str] = set()
    titles: set[str] = set()

    values = [character.get("name", ""), *character.get("aliases", [])]
    for value in values:
        if not isinstance(value, str):
            continue
        normalized = normalize_name(value)
        raw_tokens = _raw_name_tokens(normalized)
        titles.update(_extract_titles(raw_tokens))
        tokens = _clean_name_tokens(normalized)
        if not tokens:
            continue
        form = frozenset(tokens)
        forms.add(form)
        all_tokens.update(form)

    return _NameProfile(
        forms=frozenset(forms),
        tokens=frozenset(all_tokens),
        titles=frozenset(titles),
        gender=_character_gender(character),
    )


def _combine_profiles(
    left: _NameProfile,
    right: _NameProfile,
) -> _NameProfile | None:
    """Combine profiles, refusing to merge conflicting gender hints."""
    if left.gender and right.gender and left.gender != right.gender:
        return None
    return _NameProfile(
        forms=left.forms | right.forms,
        tokens=left.tokens | right.tokens,
        titles=left.titles | right.titles,
        gender=left.gender or right.gender,
    )


def _name_quality(name: str) -> tuple[int, int]:
    """Rank canonical names, preferring forms with more distinct name tokens."""
    tokens = _clean_name_tokens(normalize_name(name))
    return (len(tokens), len(name))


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
        if not key or key in seen or not _clean_name_tokens(key):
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


def _shared_single_tokens(left: _CharacterCluster, right: _CharacterCluster) -> set[str]:
    """Return single-token name forms that could link two clusters."""
    shared: set[str] = set()
    left_singles = {
        next(iter(form)) for form in left.profile.forms if len(form) == 1
    }
    right_singles = {
        next(iter(form)) for form in right.profile.forms if len(form) == 1
    }
    for token in left_singles:
        if token in right.profile.tokens:
            shared.add(token)
    for token in right_singles:
        if token in left.profile.tokens:
            shared.add(token)
    return shared


def _single_token_merge_allowed(
    left: _CharacterCluster,
    right: _CharacterCluster,
    token: str,
    clusters: list[_CharacterCluster],
) -> bool:
    """Decide whether a shared first name or surname is safe to merge.

    A one-token name is often just a first name or surname. It is only linked
    when there is no competing full name and when titles, gender, and other
    name tokens do not point at different people.
    """
    left_profile = left.profile
    right_profile = right.profile
    if (
        left_profile.gender
        and right_profile.gender
        and left_profile.gender != right_profile.gender
    ):
        return False

    other_left = left_profile.tokens - {token}
    other_right = right_profile.tokens - {token}
    if other_left and other_right and other_left != other_right:
        return False

    left_partial = not other_left
    right_partial = not other_right

    other_anchors = [
        cluster.profile
        for cluster in clusters
        if cluster is not left
        and cluster is not right
        and token in cluster.profile.tokens
        and cluster.profile.tokens != frozenset({token})
    ]

    if left_partial and right_partial:
        # A full-name entry for the same token means this partial form is
        # ambiguous. Let it attach to that full name instead of guessing.
        if other_anchors:
            return False

        if (
            left_profile.titles
            and right_profile.titles
            and left_profile.titles.isdisjoint(right_profile.titles)
            and not (
                left_profile.gender
                and right_profile.gender
                and left_profile.gender == right_profile.gender
            )
        ):
            return False

        partial_genders = {
            cluster.profile.gender
            for cluster in clusters
            if cluster.profile.tokens == frozenset({token})
        }
        if "male" in partial_genders and "female" in partial_genders:
            if not (
                left_profile.gender
                and right_profile.gender
                and left_profile.gender == right_profile.gender
            ):
                return False
        return True

    if left_partial or right_partial:
        partial = left_profile if left_partial else right_profile
        if partial.gender:
            other_anchors = [
                anchor
                for anchor in other_anchors
                if anchor.gender in (None, partial.gender)
            ]
        return not other_anchors

    # Both sides already have additional name tokens. They may only meet on a
    # single-token alias if their remaining tokens are identical.
    return True


def _profile_candidate(
    left: _CharacterCluster,
    right: _CharacterCluster,
    clusters: list[_CharacterCluster],
) -> tuple[int, frozenset[str]] | None:
    """Return the strongest safe merge candidate for two clusters."""
    if (
        left.profile.gender
        and right.profile.gender
        and left.profile.gender != right.profile.gender
    ):
        return None

    exact_forms = left.profile.forms & right.profile.forms
    multi_token_forms = [form for form in exact_forms if len(form) >= 2]
    if multi_token_forms:
        matched = max(multi_token_forms, key=lambda form: (len(form), tuple(sorted(form))))
        return 3, matched

    for token in sorted(_shared_single_tokens(left, right), key=lambda value: (-len(value), value)):
        if _single_token_merge_allowed(left, right, token, clusters):
            return 2, frozenset({token})

    return None


def _merge_clusters(
    left: _CharacterCluster,
    right: _CharacterCluster,
) -> _CharacterCluster | None:
    """Combine two clusters, preserving member order."""
    profile = _combine_profiles(left.profile, right.profile)
    if profile is None:
        return None
    return _CharacterCluster(
        members=left.members + right.members,
        profile=profile,
    )


def _resolve_clusters(characters: list[dict[str, Any]]) -> list[_CharacterCluster]:
    """Repeatedly merge the safest name-variant pairs until stable."""
    clusters = [
        _CharacterCluster(
            members=(character,),
            profile=_build_name_profile(character),
        )
        for character in characters
    ]

    while len(clusters) > 1:
        best: tuple[int, int] | None = None
        best_key: tuple[int, int, int, int] | None = None

        for left_index in range(len(clusters)):
            for right_index in range(left_index + 1, len(clusters)):
                candidate = _profile_candidate(
                    clusters[left_index],
                    clusters[right_index],
                    clusters,
                )
                if candidate is None:
                    continue
                strength, matched = candidate
                key = (strength, len(matched), -left_index, -right_index)
                if best_key is None or key > best_key:
                    best_key = key
                    best = (left_index, right_index)

        if best is None:
            break

        left_index, right_index = best
        merged = _merge_clusters(clusters[left_index], clusters[right_index])
        if merged is None:
            break
        clusters[left_index] = merged
        clusters.pop(right_index)

    return clusters


def _build_merged_character(members: tuple[dict[str, Any], ...]) -> dict[str, Any]:
    """Create one character from a cluster of duplicate entries."""
    name = max((member["name"] for member in members), key=_name_quality)

    aliases: list[str] = []
    traits: list[dict[str, str]] = []
    for member in members:
        aliases.append(member["name"])
        aliases.extend(member.get("aliases", []))
        traits = _merge_traits(traits, member.get("traits", []))

    role = "main" if any(member.get("role") == "main" for member in members) else "secondary"
    description = max(
        (member.get("description", "") for member in members),
        key=len,
    )

    return {
        "name": name,
        "role": role,
        "description": description,
        "aliases": _clean_aliases(aliases, name),
        "traits": traits,
    }


def dedupe_characters(characters: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge characters whose names or aliases refer to the same entity.

    Exact multi-token aliases are trusted. Single-token first names and
    surnames are merged only when they are unambiguous: one full-name match,
    no conflicting titles or gender clues, and no competing characters with
    the same token. The most complete name is kept as the canonical name;
    input order is preserved.
    """
    if not characters:
        return []

    clusters = _resolve_clusters(characters)
    merged = [_build_merged_character(cluster.members) for cluster in clusters]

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
