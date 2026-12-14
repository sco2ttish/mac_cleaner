import unittest

import progress


class ProgressTest(unittest.TestCase):
    def test_phase_running_then_done(self):
        progress.set_phase("Finding large files…")
        self.assertTrue(progress.get()["running"])
        self.assertEqual(progress.get()["phase"], "Finding large files…")

        progress.done()
        self.assertFalse(progress.get()["running"])


if __name__ == "__main__":
    unittest.main()
