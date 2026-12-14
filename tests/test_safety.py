import os
import tempfile
import unittest
from pathlib import Path

import safety
from scan import ScanItem


class SafetyTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self._orig_home = safety.HOME
        self._orig_trash = safety.TRASH
        safety.HOME = self.tmp.resolve()
        safety.TRASH = self.tmp / ".Trash"

    def tearDown(self):
        safety.HOME = self._orig_home
        safety.TRASH = self._orig_trash
        self._tmp.cleanup()

    def test_rejects_symlink_escape(self):
        link = self.tmp / "link"
        link.symlink_to("/etc/passwd")
        accepted, rejected = safety.validate_selection([str(link)], [])
        self.assertEqual(accepted, [])
        self.assertTrue(any("outside home" in r["reason"] for r in rejected))

    def test_rejects_traversal(self):
        p = Path.home() / ".." / ".." / "etc" / "passwd"
        accepted, rejected = safety.validate_selection([str(p)], [])
        self.assertEqual(accepted, [])
        self.assertTrue(any("outside home" in r["reason"] for r in rejected))

    def test_rejects_home_and_never_delete(self):
        accepted, rejected = safety.validate_selection([str(safety.HOME)], [])
        self.assertEqual(accepted, [])
        self.assertTrue(any("home" in r["reason"] for r in rejected))

        docs = Path.home() / "Documents" / "x"
        accepted, rejected = safety.validate_selection([str(docs)], [])
        self.assertEqual(accepted, [])
        self.assertTrue(any("protected" in r["reason"] for r in rejected))

    def test_rejects_symlink_into_protected_dir(self):
        # Restore the real HOME so the resolved target (~/Documents) is "under home".
        orig_home = safety.HOME
        safety.HOME = Path.home().resolve()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                link = Path(tmp) / "link_to_docs"
                link.symlink_to(Path.home() / "Documents")
                accepted, rejected = safety.validate_selection([str(link)], [])
        finally:
            safety.HOME = orig_home
        self.assertEqual(accepted, [])
        self.assertTrue(any("protected" in r["reason"] for r in rejected))

    def test_accepts_valid_in_scan_path(self):
        f = self.tmp / "cache.bin"
        f.write_bytes(b"x")
        items = [ScanItem(path=str(f), bytes=1, kind="cache")]
        accepted, rejected = safety.validate_selection([str(f)], items)
        self.assertEqual(len(accepted), 1)
        self.assertEqual(os.path.realpath(accepted[0]), os.path.realpath(str(f)))
        self.assertEqual(rejected, [])

    def test_rejects_selected_path_that_resolves_to_other_scan_item(self):
        # Selecting a symlink must not delete a different scanned item.
        real_item = self.tmp / ".nvm"
        real_item.mkdir()
        link = self.tmp / "Caches"
        link.symlink_to(real_item)
        items = [ScanItem(path=str(real_item), bytes=0, kind="appdata")]
        accepted, rejected = safety.validate_selection([str(link)], items)
        self.assertEqual(accepted, [])
        self.assertTrue(any("not in scan" in r["reason"] for r in rejected))

    def test_rejects_non_selectable_item(self):
        snap = self.tmp / "snapshot"
        snap.mkdir()
        items = [ScanItem(path=str(snap), bytes=0, kind="backup", selectable=False)]
        accepted, rejected = safety.validate_selection([str(snap)], items)
        self.assertEqual(accepted, [])
        self.assertTrue(any("selectable" in r["reason"] for r in rejected))

    def test_trash_collision_renames(self):
        safety.TRASH.mkdir(parents=True, exist_ok=True)
        (safety.TRASH / "collision.txt").write_text("ORIGINAL")
        src = self.tmp / "collision.txt"
        src.write_text("NEW")
        result = safety.delete_path(str(src), "trash")
        self.assertEqual(result["status"], "ok")
        self.assertEqual((safety.TRASH / "collision.txt").read_text(), "ORIGINAL")
        others = [p for p in safety.TRASH.iterdir() if p.name != "collision.txt"]
        self.assertEqual(len(others), 1)
        self.assertEqual(others[0].read_text(), "NEW")

    def test_permanent_delete(self):
        d = self.tmp / "dir"
        d.mkdir()
        (d / "f.txt").write_text("x")
        result = safety.delete_path(str(d), "permanent")
        self.assertEqual(result["status"], "ok")
        self.assertFalse(d.exists())

    def test_permanent_delete_symlink_does_not_follow(self):
        target = self.tmp / "target.txt"
        target.write_text("keep me")
        link = self.tmp / "link.txt"
        link.symlink_to(target)
        result = safety.delete_path(str(link), "permanent")
        self.assertEqual(result["status"], "ok")
        self.assertFalse(link.exists())
        self.assertEqual(target.read_text(), "keep me")


if __name__ == "__main__":
    unittest.main()
