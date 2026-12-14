import os
import tempfile
import unittest
from pathlib import Path

import providers


class ProvidersTest(unittest.TestCase):
    def test_save_config_is_owner_only(self):
        orig = providers.CONFIG_PATH
        with tempfile.TemporaryDirectory() as tmp:
            providers.CONFIG_PATH = Path(tmp) / "config.json"
            try:
                providers.save_config("openai", {"api_key": "sk-test"})
                mode = os.stat(providers.CONFIG_PATH).st_mode & 0o777
                self.assertEqual(mode, 0o600)
            finally:
                providers.CONFIG_PATH = orig

    def test_custom_openai_provider_roundtrip(self):
        orig = providers.CONFIG_PATH
        with tempfile.TemporaryDirectory() as tmp:
            providers.CONFIG_PATH = Path(tmp) / "config.json"
            try:
                providers.save_config(
                    "custom",
                    {
                        "api_type": "openai",
                        "base_url": "http://localhost:11434/v1",
                        "model": "qwen3:4b",
                        "api_key": "sk-test",
                    },
                )
                p = providers.load_config()
                self.assertIsNotNone(p)
                self.assertEqual(p.api_type, "openai")
                self.assertEqual(p.base_url, "http://localhost:11434/v1")
                self.assertEqual(p.model, "qwen3:4b")
                self.assertEqual(p.auth, "bearer_key")
                self.assertEqual(p.api_key, "sk-test")
            finally:
                providers.CONFIG_PATH = orig

    def test_custom_anthropic_auth_and_headers(self):
        p = providers._from_config(
            {
                "provider": "custom",
                "api_type": "anthropic",
                "base_url": "https://proxy.example.com/v1/",
                "model": "claude-x",
                "api_key": "k",
                "extra_headers": {"x-custom": "v"},
            }
        )
        self.assertEqual(p.auth, "anthropic_key")
        self.assertEqual(p.base_url, "https://proxy.example.com/v1")
        self.assertEqual(p.extra_headers, {"x-custom": "v"})


if __name__ == "__main__":
    unittest.main()
