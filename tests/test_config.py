"""Tests for runtime configuration defaults."""

from __future__ import annotations

import unittest

from backend.config import Settings


class SettingsDefaultsTests(unittest.TestCase):
    def test_default_model_is_luna_6(self) -> None:
        settings = Settings(api_key="test-key")
        self.assertEqual(settings.model, "gpt-6-luna")


if __name__ == "__main__":
    unittest.main()
