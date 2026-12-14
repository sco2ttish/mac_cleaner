import unittest
from pathlib import Path

from classify import heuristic_tier
from scan import ScanItem

HOME = Path.home()


class ClassifyTest(unittest.TestCase):
    def test_known_cache_is_safe(self):
        item = ScanItem(path=str(HOME / ".npm"), bytes=0, kind="cache")
        self.assertEqual(heuristic_tier(item), "safe")

    def test_docs_is_keep(self):
        item = ScanItem(path=str(HOME / "Documents" / "x"), bytes=0, kind="bigfile")
        self.assertEqual(heuristic_tier(item), "keep")

    def test_appdata_is_review(self):
        item = ScanItem(path=str(HOME / ".nvm"), bytes=0, kind="appdata")
        self.assertEqual(heuristic_tier(item), "review")

    def test_previous_is_backup(self):
        item = ScanItem(
            path=str(
                HOME / "Library" / "Application Support" / "winebottle" / "Runtimes" / "foo.previous"
            ),
            bytes=0,
            kind="backup",
        )
        self.assertEqual(heuristic_tier(item), "review")

    def test_prefix_trick_is_not_safe(self):
        # "Library/CachesEvil" must NOT match the "Library/Caches" whitelist.
        item = ScanItem(path=str(HOME / "Library" / "CachesEvil"), bytes=0, kind="cache")
        self.assertNotEqual(heuristic_tier(item), "safe")

    def test_claude_vm_is_keep(self):
        item = ScanItem(
            path=str(
                HOME / "Library" / "Application Support" / "Claude" / "vm_bundles" / "claudevm.bundle" / "rootfs.img"
            ),
            bytes=0,
            kind="bigfile",
        )
        self.assertEqual(heuristic_tier(item), "keep")

    def test_coresimulator_is_review(self):
        # Simulator devices/app data is not a regenerable cache — must not be "safe".
        item = ScanItem(
            path=str(HOME / "Library" / "Developer" / "CoreSimulator"), bytes=0, kind="cache"
        )
        self.assertEqual(heuristic_tier(item), "review")


if __name__ == "__main__":
    unittest.main()
