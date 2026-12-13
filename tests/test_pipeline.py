"""Tests for the reusable text-extraction pipeline service."""

from __future__ import annotations

import unittest

from backend.config import Settings
from backend.errors import InputError
from backend.pipeline import extract_from_text


class ExtractFromTextTests(unittest.TestCase):
    def test_empty_text_is_rejected(self) -> None:
        with self.assertRaises(InputError):
            extract_from_text("   ")

    def test_text_over_the_limit_is_rejected(self) -> None:
        settings = Settings(api_key="test-key", max_input_chars=10)
        with self.assertRaises(InputError):
            extract_from_text("x" * 11, settings=settings)


if __name__ == "__main__":
    unittest.main()
