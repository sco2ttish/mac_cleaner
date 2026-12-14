import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import scan
from scan import collect_items


class ScanTest(unittest.TestCase):
    def test_collect_items_finds_caches_and_bigfiles(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            cache_dir = home / "Library" / "Caches"
            cache_dir.mkdir(parents=True)
            (cache_dir / "foo.bin").write_bytes(b"x" * 1234)

            big = home / "big.bin"
            with open(big, "wb") as f:
                f.truncate(600 * 1024 * 1024)

            items = collect_items(home)
            by_kind = {}
            for it in items:
                by_kind.setdefault(it.kind, []).append(it)

            cache_paths = [it.path for it in by_kind.get("cache", [])]
            self.assertTrue(
                any("Library/Caches" in p for p in cache_paths), cache_paths
            )

            bigfiles = by_kind.get("bigfile", [])
            self.assertIn(str(big), [it.path for it in bigfiles])
            big_item = next(it for it in bigfiles if it.path == str(big))
            self.assertEqual(big_item.bytes, 600 * 1024 * 1024)

    def test_collect_items_finds_backup_dirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            prev = (
                home
                / "Library"
                / "Application Support"
                / "winebottle"
                / "Runtimes"
                / "sikarugir-10.0_6.previous"
            )
            prev.mkdir(parents=True)
            (prev / "runtime.bin").write_bytes(b"y" * 2048)

            items = collect_items(home)
            backup_paths = [it.path for it in items if it.kind == "backup"]
            self.assertTrue(
                any("sikarugir-10.0_6.previous" in p for p in backup_paths),
                backup_paths,
            )

    def test_bigfiles_found_despite_find_nonzero_exit(self):
        # `find` exits non-zero on permission errors while still printing matches;
        # the scan must not discard those matches.
        with tempfile.TemporaryDirectory() as tmp:
            big = Path(tmp) / "big.bin"
            big.write_bytes(b"x")
            fake = subprocess.CompletedProcess(
                args=["find"], returncode=1, stdout=f"{big}\n", stderr="error"
            )
            with patch("scan.subprocess.run", return_value=fake):
                items = scan._collect_big_files(Path(tmp))
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0].path, str(big))
            self.assertEqual(items[0].kind, "bigfile")

    def test_dir_listing_lists_top_level(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "sub").mkdir()
            (d / "sub" / "f.txt").write_bytes(b"x" * 100)
            (d / "big.bin").write_bytes(b"y" * 10000)
            listing = scan._dir_listing(d)
            names = [n for n, _ in listing]
            self.assertIn("big.bin", names)
            self.assertIn("sub", names)


if __name__ == "__main__":
    unittest.main()
