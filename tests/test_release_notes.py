"""Tests for scripts/release_notes.py, with a small repository of their own."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from release_notes import notes  # noqa: E402

# Not the settings of the person who runs the tests.
SETTINGS = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    **{f"GIT_{who}_{what}": "test" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")},
}


class ReleaseNotesTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.root = self.folder / "repository"
        (self.root / "docs/releases").mkdir(parents=True)
        self.git("init", "-q", "-b", "main")
        self.commit("Start the project")

    def git(self, *arguments):
        subprocess.run(["git", *arguments], cwd=self.root, env={**os.environ, **SETTINGS}, check=True)

    def commit(self, message):
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def merge(self, number, title):
        self.git("switch", "-q", "-c", "work")
        self.commit("A step on the way")
        self.git("switch", "-q", "main")
        message = f"Merge pull request #{number} from someone/work"
        self.git("merge", "-q", "--no-ff", "work", "-m", message, "-m", title)
        self.git("branch", "-q", "-D", "work")

    def release(self, version, text="Text."):
        (self.root / f"docs/releases/{version}.md").write_text(f"{text}\n", encoding="utf-8")
        self.git("tag", version)

    def test_first_release(self):
        self.merge(1, "feat: 起動時間を表示する")
        self.release("v0.1.0", "最初の版")
        self.assertEqual(
            notes(self.root, "v0.1.0"),
            "最初の版\n\n## Changes\n\n- feat: 起動時間を表示する (#1)\n- Start the project\n",
        )

    def test_only_the_changes_since_the_release_before(self):
        self.merge(1, "one")
        self.release("v0.9.0")
        self.merge(2, "two")
        self.commit("Without a pull request")
        self.release("v0.10.0")
        self.merge(3, "three")
        self.release("v0.11.0")
        expected = "Text.\n\n## Changes since v0.9.0\n\n- Without a pull request\n- two (#2)\n"
        self.assertEqual(notes(self.root, "v0.10.0"), expected)
        self.assertIn("since v0.10.0\n\n- three (#3)\n", notes(self.root, "v0.11.0"))

        # The same later, and in another clone.
        self.merge(4, "four")
        self.git("clone", "-q", ".", str(self.folder / "clone"))
        (self.folder / "clone/docs/releases").mkdir(parents=True)
        (self.folder / "clone/docs/releases/v0.10.0.md").write_text("Text.\n")
        self.assertEqual(notes(self.folder / "clone", "v0.10.0"), expected)

    def test_release_after_a_candidate(self):
        self.release("v1.0.0-rc1")
        self.merge(1, "one")
        self.release("v1.0.0")
        self.merge(2, "two")
        self.release("v1.1.0")
        self.assertIn("since v1.0.0-rc1\n\n- one (#1)\n", notes(self.root, "v1.0.0"))
        self.assertIn("since v1.0.0\n\n- two (#2)\n", notes(self.root, "v1.1.0"))

    def test_what_is_missing(self):
        with self.assertRaisesRegex(FileNotFoundError, "write the notes"):
            notes(self.root, "v0.1.0")
        (self.root / "docs/releases/v0.1.0.md").write_text("Text.")
        with self.assertRaisesRegex(ValueError, "there is no tag v0.1.0"):
            notes(self.root, "v0.1.0")
        with self.assertRaisesRegex(ValueError, "must be like"):
            notes(self.root, "../v0.1.0")

    def test_clone_without_the_history(self):
        self.release("v0.1.0")
        self.commit("Another")
        self.git("tag", "v0.2.0")
        clone = self.folder / "clone"
        self.git("clone", "-q", "--depth", "1", self.root.as_uri(), str(clone))
        (clone / "docs/releases").mkdir(parents=True)
        (clone / "docs/releases/v0.2.0.md").write_text("Text.")
        with self.assertRaisesRegex(ValueError, "unshallow"):
            notes(clone, "v0.2.0")


if __name__ == "__main__":
    unittest.main()
