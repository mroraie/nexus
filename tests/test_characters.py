"""Tests for character parsing, validation, normalization, and de-duplication."""

from __future__ import annotations

import unittest

from backend.characters import (
    dedupe_characters,
    link_relationship_traits,
    normalize_name,
    parse_model_json,
    validate_characters,
)
from backend.errors import ValidationError


def make_trait(
    category: str = "personality",
    value: str = "brave",
    evidence: str = "Elara laughed.",
) -> dict:
    """Build a trait dictionary for tests."""
    return {"category": category, "value": value, "evidence": evidence}


def make_character(
    name: str,
    role: str = "secondary",
    description: str = "",
    aliases: list[str] | None = None,
    traits: list[dict] | None = None,
) -> dict:
    """Build a character dictionary for tests."""
    return {
        "name": name,
        "role": role,
        "description": description,
        "aliases": aliases or [],
        "traits": traits or [],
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
                    "traits": [
                        {
                            "category": "Personality",
                            "value": " brave ",
                            "evidence": " Elara laughed. ",
                        },
                        {
                            "category": "mystery",
                            "value": "curious",
                            "evidence": "She wondered.",
                        },
                    ],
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
        self.assertEqual(
            characters[0]["traits"],
            [
                {
                    "category": "personality",
                    "value": "brave",
                    "evidence": "Elara laughed.",
                },
                {
                    "category": "other",
                    "value": "curious",
                    "evidence": "She wondered.",
                },
            ],
        )
        self.assertEqual(characters[1]["role"], "secondary")
        self.assertEqual(characters[1]["aliases"], [])
        self.assertEqual(characters[1]["traits"], [])

    def test_generic_references_are_not_kept_as_aliases(self) -> None:
        payload = {
            "characters": [
                {
                    "name": "Elara",
                    "aliases": ["he", "her brother", "the old man", "Ellie"],
                }
            ]
        }

        aliases = validate_characters(payload)[0]["aliases"]

        self.assertEqual(aliases, ["Ellie"])

    def test_trait_categories_are_canonicalized(self) -> None:
        payload = {
            "characters": [
                {
                    "name": "Elara",
                    "traits": [
                        make_trait("physical appearance", "dark hair", "Her dark hair."),
                        make_trait("job", "cartographer", "She drew maps."),
                        make_trait("skills", "mapping", "She drew maps."),
                        make_trait("family", "Finn's sister", "Her brother, Finn."),
                        make_trait("personality trait", "brave", "She walked on."),
                        make_trait("mystery", "secretive", "She told no one."),
                    ],
                }
            ]
        }

        categories = [
            trait["category"]
            for trait in validate_characters(payload)[0]["traits"]
        ]

        self.assertEqual(
            categories,
            [
                "appearance",
                "occupation",
                "ability",
                "relationship",
                "personality",
                "other",
            ],
        )

    def test_traits_are_deduplicated_with_the_strongest_evidence(self) -> None:
        payload = {
            "characters": [
                {
                    "name": "Elara",
                    "traits": [
                        make_trait("occupation", "cartographer", "She drew maps."),
                        make_trait(
                            "job",
                            "Cartographer",
                            "She drew every map in the region.",
                        ),
                        make_trait("age", 42, "She was forty-two."),
                    ],
                }
            ]
        }

        traits = validate_characters(payload)[0]["traits"]

        self.assertEqual(
            traits,
            [
                {
                    "category": "occupation",
                    "value": "cartographer",
                    "evidence": "She drew every map in the region.",
                },
                {
                    "category": "age",
                    "value": "42",
                    "evidence": "She was forty-two.",
                },
            ],
        )

    def test_traits_without_value_or_evidence_are_skipped(self) -> None:
        payload = {
            "characters": [
                {
                    "name": "Elara",
                    "traits": [
                        "not an object",
                        {"category": "ability", "value": "mapping", "evidence": ""},
                        {"category": "ability", "value": "", "evidence": "She drew maps."},
                        make_trait("ability", "mapping", "She drew maps."),
                    ],
                }
            ]
        }

        traits = validate_characters(payload)[0]["traits"]

        self.assertEqual(
            traits,
            [
                {
                    "category": "ability",
                    "value": "mapping",
                    "evidence": "She drew maps.",
                }
            ],
        )

    def test_traits_must_be_a_list(self) -> None:
        payload = {"characters": [{"name": "Elara", "traits": "brave"}]}

        self.assertEqual(validate_characters(payload)[0]["traits"], [])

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

    def test_duplicate_characters_merge_traits(self) -> None:
        characters = [
            make_character(
                "Elara",
                traits=[
                    make_trait("personality", "brave", "Elara laughed."),
                    make_trait(
                        "relationship",
                        "Finn's sister",
                        "her younger brother, Finn",
                    ),
                ],
            ),
            make_character(
                "elara",
                role="main",
                traits=[
                    make_trait(
                        "personality",
                        "Brave",
                        "Elara climbed the stairs alone.",
                    ),
                    make_trait("appearance", "dark hair", "her dark hair"),
                ],
            ),
        ]

        result = dedupe_characters(characters)

        self.assertEqual(len(result), 1)
        self.assertEqual(len(result[0]["traits"]), 3)
        self.assertEqual(
            result[0]["traits"][0]["evidence"],
            "Elara climbed the stairs alone.",
        )
        self.assertEqual(result[0]["traits"][1]["category"], "relationship")
        self.assertEqual(result[0]["traits"][2]["category"], "appearance")

    def test_characters_without_traits_are_supported(self) -> None:
        characters = [
            {
                "name": "Elara",
                "role": "secondary",
                "description": "",
                "aliases": [],
            }
        ]

        self.assertEqual(dedupe_characters(characters)[0]["traits"], [])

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

    def test_english_name_variants_are_merged(self) -> None:
        characters = [
            make_character("Mohammad Ahmadi", role="main"),
            make_character("Mr. Ahmadi"),
            make_character("Mohammad"),
            make_character("Ahmadi"),
        ]

        result = dedupe_characters(characters)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["name"], "Mohammad Ahmadi")
        self.assertEqual(result[0]["role"], "main")
        self.assertEqual(
            set(result[0]["aliases"]),
            {"Mr. Ahmadi", "Mohammad", "Ahmadi"},
        )

    def test_persian_name_variants_are_merged(self) -> None:
        characters = [
            make_character("محمد احمدی", role="main"),
            make_character("آقای احمدی"),
            make_character("محمد"),
            make_character("احمدی"),
        ]

        result = dedupe_characters(characters)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["name"], "محمد احمدی")
        self.assertEqual(
            set(result[0]["aliases"]),
            {"آقای احمدی", "محمد", "احمدی"},
        )

    def test_validation_and_dedupe_resolve_name_variants_together(self) -> None:
        payload = {
            "characters": [
                {"name": "محمد احمدی", "role": "main"},
                {"name": "آقای احمدی"},
                {"name": "محمد"},
                {"name": "احمدی"},
            ]
        }

        result = dedupe_characters(validate_characters(payload))

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["name"], "محمد احمدی")

    def test_shared_first_name_alias_does_not_merge_distinct_people(self) -> None:
        characters = [
            make_character("Mohammad Ahmadi", aliases=["Mohammad"]),
            make_character("Mohammad Rezaei", aliases=["Mohammad"]),
        ]

        result = dedupe_characters(characters)

        self.assertEqual([character["name"] for character in result], [
            "Mohammad Ahmadi",
            "Mohammad Rezaei",
        ])

    def test_shared_surname_alias_does_not_merge_siblings(self) -> None:
        characters = [
            make_character("John Smith", aliases=["Smith"]),
            make_character("Jane Smith", aliases=["Smith"]),
        ]

        result = dedupe_characters(characters)

        self.assertEqual([character["name"] for character in result], [
            "John Smith",
            "Jane Smith",
        ])

    def test_ambiguous_surname_is_not_merged(self) -> None:
        characters = [
            make_character("Mohammad Ahmadi"),
            make_character("Sara Ahmadi"),
            make_character("Ahmadi"),
        ]

        result = dedupe_characters(characters)

        self.assertEqual(len(result), 3)

    def test_gender_clue_resolves_a_shared_surname(self) -> None:
        characters = [
            make_character(
                "Mohammad Ahmadi",
                traits=[make_trait("gender", "male", "he")],
            ),
            make_character(
                "Sara Ahmadi",
                traits=[make_trait("gender", "female", "she")],
            ),
            make_character("Mr. Ahmadi"),
        ]

        result = dedupe_characters(characters)

        self.assertEqual(
            [character["name"] for character in result],
            ["Mohammad Ahmadi", "Sara Ahmadi"],
        )
        self.assertIn("Mr. Ahmadi", result[0]["aliases"])

    def test_title_like_surnames_are_preserved(self) -> None:
        characters = [
            make_character("Martin Luther King"),
            make_character("Martin Luther"),
        ]

        result = dedupe_characters(characters)

        self.assertEqual([character["name"] for character in result], [
            "Martin Luther King",
            "Martin Luther",
        ])

    def test_conflicting_titles_do_not_merge_partial_names(self) -> None:
        characters = [
            make_character("Dr. Smith"),
            make_character("Mrs. Smith"),
        ]

        result = dedupe_characters(characters)

        self.assertEqual(len(result), 2)

    def test_explicit_middle_name_alias_merges(self) -> None:
        characters = [
            make_character(
                "Mohammad Ahmadi",
                aliases=["Mohammad Ali Ahmadi"],
            ),
            make_character("Mohammad Ali Ahmadi"),
        ]

        result = dedupe_characters(characters)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["name"], "Mohammad Ali Ahmadi")
        self.assertIn("Mohammad Ahmadi", result[0]["aliases"])

    def test_most_complete_name_becomes_canonical(self) -> None:
        characters = [
            make_character("Ahmadi"),
            make_character("Mohammad Ahmadi"),
        ]

        result = dedupe_characters(characters)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["name"], "Mohammad Ahmadi")
        self.assertIn("Ahmadi", result[0]["aliases"])


class LinkRelationshipTraitsTests(unittest.TestCase):
    def test_relationships_to_known_characters_are_kept(self) -> None:
        characters = [
            make_character(
                "Elara",
                traits=[
                    make_trait(
                        "relationship",
                        "Finn's sister",
                        "her younger brother, Finn",
                    ),
                    make_trait(
                        "relationship",
                        "a stranger's daughter",
                        "the stranger's daughter",
                    ),
                    make_trait("personality", "brave", "She walked on."),
                ],
            ),
            make_character("Finn"),
        ]

        result = link_relationship_traits(characters)

        self.assertEqual(
            [trait["value"] for trait in result[0]["traits"]],
            ["Finn's sister", "brave"],
        )
        self.assertEqual(result[1]["traits"], [])

    def test_relationship_values_may_reference_an_alias(self) -> None:
        characters = [
            make_character(
                "Elara",
                traits=[
                    make_trait(
                        "relationship",
                        "Finny's sister",
                        "her brother, Finny",
                    )
                ],
            ),
            make_character("Finn", aliases=["Finny"]),
        ]

        result = link_relationship_traits(characters)

        self.assertEqual(result[0]["traits"][0]["value"], "Finny's sister")

    def test_self_only_relationships_are_dropped(self) -> None:
        characters = [
            make_character(
                "Elara",
                traits=[
                    make_trait(
                        "relationship",
                        "Elara's reflection",
                        "her own reflection",
                    )
                ],
            )
        ]

        self.assertEqual(link_relationship_traits(characters)[0]["traits"], [])

    def test_short_aliases_do_not_match_inside_other_names(self) -> None:
        characters = [
            make_character(
                "Elara",
                traits=[
                    make_trait(
                        "relationship",
                        "Elara's reflection",
                        "her own reflection",
                    )
                ],
            ),
            make_character("Finn", aliases=["El"]),
        ]

        self.assertEqual(link_relationship_traits(characters)[0]["traits"], [])

    def test_names_inside_unrelated_words_do_not_link(self) -> None:
        characters = [
            make_character(
                "Elara",
                traits=[
                    make_trait(
                        "relationship",
                        "Finnish tradition",
                        "a Finnish tradition",
                    )
                ],
            ),
            make_character("Finn"),
        ]

        self.assertEqual(link_relationship_traits(characters)[0]["traits"], [])

    def test_persian_relationships_are_linked(self) -> None:
        characters = [
            make_character(
                "نگار",
                traits=[
                    make_trait(
                        "relationship",
                        "خواهر آرش",
                        "خواهر آرش بود.",
                    )
                ],
            ),
            make_character("آرش"),
        ]

        result = link_relationship_traits(characters)

        self.assertEqual(result[0]["traits"][0]["value"], "خواهر آرش")


if __name__ == "__main__":
    unittest.main()
