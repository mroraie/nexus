"""Tests for the Nexus HTTP API."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api import TraitCategory, app
from backend.characters import TRAIT_CATEGORY_ALIASES
from backend.errors import ConfigError, ExtractionError, InputError

SAMPLE_CHARACTERS = [
    {
        "name": "Elara",
        "role": "main",
        "description": "The young heroine.",
        "aliases": ["Ellie"],
        "traits": [
            {
                "category": "personality",
                "value": "brave",
                "evidence": "Elara laughed and walked on.",
            },
            {
                "category": "relationship",
                "value": "Finn's sister",
                "evidence": "her younger brother, Finn",
            },
        ],
    },
    {
        "name": "Finn",
        "role": "secondary",
        "description": "Elara's younger brother.",
        "aliases": [],
        "traits": [
            {
                "category": "relationship",
                "value": "Elara's brother",
                "evidence": "her younger brother, Finn",
            }
        ],
    },
]


class ApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_health(self) -> None:
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_trait_categories_match_the_validation_layer(self) -> None:
        self.assertEqual(
            set(TraitCategory.__args__),
            set(TRAIT_CATEGORY_ALIASES.values()),
        )

    @patch("backend.api.extract_from_text", return_value=SAMPLE_CHARACTERS)
    def test_extract_returns_characters(self, extract_mock) -> None:
        response = self.client.post(
            "/api/extract",
            json={"text": "  A story about Elara and Finn.  "},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["characters"], SAMPLE_CHARACTERS)
        extract_mock.assert_called_once_with("A story about Elara and Finn.")

    def test_whitespace_text_is_rejected(self) -> None:
        response = self.client.post("/api/extract", json={"text": "   "})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "Text must not be empty.")

    def test_missing_text_is_rejected(self) -> None:
        response = self.client.post("/api/extract", json={})
        self.assertEqual(response.status_code, 422)

    @patch(
        "backend.api.extract_from_text",
        side_effect=InputError("Input is too long."),
    )
    def test_input_error_maps_to_400(self, extract_mock) -> None:
        response = self.client.post("/api/extract", json={"text": "A story."})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "Input is too long.")

    @patch(
        "backend.api.extract_from_text",
        side_effect=ExtractionError("The API request timed out."),
    )
    def test_extraction_error_maps_to_502(self, extract_mock) -> None:
        response = self.client.post("/api/extract", json={"text": "A story."})
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()["detail"], "The API request timed out.")

    @patch(
        "backend.api.extract_from_text",
        side_effect=ConfigError("OPENAI_API_KEY is not set."),
    )
    def test_config_error_maps_to_500_without_leaking_details(
        self,
        extract_mock,
    ) -> None:
        response = self.client.post("/api/extract", json={"text": "A story."})
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("OPENAI_API_KEY", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()
