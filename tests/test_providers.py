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


if __name__ == "__main__":
    unittest.main()
