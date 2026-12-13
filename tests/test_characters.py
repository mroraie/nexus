"""Tests for character parsing, validation, and de-duplication."""

from __future__ import annotations

import unittest

from backend.characters import (
    dedupe_characters,
    normalize_name,
    parse_model_json,
    validate_characters,
)
from backend.errors import ValidationError


def make_character(
    name: str,
    role: str = "secondary",
    description: str = "",
    aliases: list[str] | None = None,
) -> dict:
    """Build a character dictionary for tests."""
    return {
        "name": name,
        "role": role,
        "description": description,
        "aliases": aliases or [],
    }


class ParseModelJsonTests(unittest.TestCase):
    def test_plain_json(self) -> None:
        self.assertEqual(parse_model_json('{"characters": []}'), {"characters": []})

    def test_fenced_json(self) -> None:
        raw = '```json\n{"characters": [{"name": "Elara"}]}\n```'
        self.assertEqual(
            parse_model_json(raw),
            {"characters": [{"name": "Elara"}]},
        )

    def test_json_embedded_in_text(self) -> None:
        raw = 'Here is the result:\n{"characters": []}\nDone.'
        self.assertEqual(parse_model_json(raw), {"characters": []})

    def test_invalid_json_raises(self) -> None:
        with self.assertRaises(ValidationError):
            parse_model_json("not a JSON response")

    def test_non_object_json_raises(self) -> None:
        with self.assertRaises(ValidationError):
            parse_model_json('["Elara"]')


class NormalizeNameTests(unittest.TestCase):
    def test_case_and_whitespace_are_ignored(self) -> None:
        self.assertEqual(normalize_name("  Elara  "), normalize_name("elara"))

    def test_arabic_and_persian_letter_variants_match(self) -> None:
        self.assertEqual(normalize_name("علي"), normalize_name("علی"))
        self.assertEqual(normalize_name("كوروش"), normalize_name("کوروش"))

    def test_zero_width_non_joiner_matches_a_space(self) -> None:
        self.assertEqual(normalize_name("نیمه\u200cشب"), normalize_name("نیمه شب"))

    def test_diacritics_are_removed(self) -> None:
        self.assertEqual(normalize_name("عَلِی"), normalize_name("علی"))


class ValidateCharactersTests(unittest.TestCase):
    def test_valid_payload_is_cleaned(self) -> None:
        payload = {
            "characters": [
                {
                    "name": "  Elara ",
                    "role": "protagonist",
                    "description": " The heroine. ",
                    "aliases": ["Ellie", "Elara", "  "],
                },
                {
                    "name": "Finn",
                    "role": "supporting",
                    "description": "Her brother.",
                },
            ]
        }

        characters = validate_characters(payload)

        self.assertEqual(len(characters), 2)
        self.assertEqual(characters[0]["name"], "Elara")
        self.assertEqual(characters[0]["role"], "main")
        self.assertEqual(characters[0]["description"], "The heroine.")
        self.assertEqual(characters[0]["aliases"], ["Ellie"])
        self.assertEqual(characters[1]["role"], "secondary")
        self.assertEqual(characters[1]["aliases"], [])

    def test_unknown_role_defaults_to_secondary(self) -> None:
        characters = validate_characters(
            {"characters": [{"name": "Mira", "role": "mysterious"}]}
        )
        self.assertEqual(characters[0]["role"], "secondary")

    def test_invalid_entries_are_skipped(self) -> None:
        payload = {
            "characters": [
                "not an object",
                {"role": "main"},
                {"name": "   ", "role": "main"},
                {"name": "Master Corin", "role": "main"},
            ]
        }

        characters = validate_characters(payload)

        self.assertEqual(len(characters), 1)
        self.assertEqual(characters[0]["name"], "Master Corin")

    def test_missing_characters_array_raises(self) -> None:
        with self.assertRaises(ValidationError):
            validate_characters({})

    def test_characters_must_be_a_list(self) -> None:
        with self.assertRaises(ValidationError):
            validate_characters({"characters": "Elara"})


class DedupeCharactersTests(unittest.TestCase):
    def test_duplicate_names_are_merged(self) -> None:
        characters = [
            make_character("Elara"),
            make_character("elara", role="main", description="The heroine."),
        ]

        result = dedupe_characters(characters)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["role"], "main")
        self.assertEqual(result[0]["description"], "The heroine.")

    def test_alias_links_to_existing_character(self) -> None:
        characters = [
            make_character("Master Corin", aliases=["Corin"]),
            make_character("Corin", role="main"),
        ]

        result = dedupe_characters(characters)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["role"], "main")
        self.assertIn("Corin", result[0]["aliases"])

    def test_merged_aliases_are_deduplicated(self) -> None:
        characters = [
            make_character("Elara", aliases=["Ellie"]),
            make_character("Ellie", aliases=["Elara", "Ellie"]),
        ]

        result = dedupe_characters(characters)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["aliases"], ["Ellie"])

    def test_persian_name_variants_are_merged(self) -> None:
        characters = [
            make_character("علي", role="main"),
            make_character("علی", description="قهرمان داستان."),
        ]

        result = dedupe_characters(characters)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["description"], "قهرمان داستان.")

    def test_distinct_characters_are_kept_in_order(self) -> None:
        characters = [
            make_character("Elara"),
            make_character("Finn"),
            make_character("Mira"),
        ]

        result = dedupe_characters(characters)

        self.assertEqual([character["name"] for character in result], ["Elara", "Finn", "Mira"])


if __name__ == "__main__":
    unittest.main()
