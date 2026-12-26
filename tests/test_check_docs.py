"""Tests for scripts/check_docs.py."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from check_docs import check  # noqa: E402

REQUIREMENTS = """
| ID | 要求 | 理由 | 優先度 | 対応 |
|---|---|---|---|---|
| REQ-001 | a | r | 必須 | F01 |
| REQ-002 | b | r | 必須 | 手引き |
"""
FEATURE = """
| 項目 | 内容 |
|---|---|
| 状態 | 未着手 |
| 対応する要求 | REQ-001 |
| テスト | なし |
"""
STATUS = """
| 機能 | 内容 | 状態 |
|---|---|---|
| [F01](features/F01-a.md) | a | 未着手 |
"""


class CheckDocsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.write("docs/requirements.md", REQUIREMENTS)
        self.write("docs/features/F01-a.md", FEATURE)
        self.write("docs/STATUS.md", STATUS)
        self.write("docs/architecture.md", "`boot.py`、sent.c")

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def assert_problem(self, expected):
        problems = check(self.root)
        self.assertTrue(any(expected in p for p in problems), problems)

    def test_consistent_documents_pass(self):
        self.assertEqual(check(self.root), [])

    def test_this_repository_passes(self):
        self.assertEqual(check(ROOT), [])

    def test_undefined_requirement(self):
        self.write("docs/features/F01-a.md", FEATURE.replace("REQ-001", "REQ-001, REQ-009"))
        self.assert_problem("REQ-009 is not defined")

    def test_requirement_missing_from_feature(self):
        self.write("docs/requirements.md", REQUIREMENTS + "| REQ-003 | c | r | 必須 | F01 |\n")
        self.assert_problem("F01: REQ-003 is missing")

    def test_feature_missing_from_requirement(self):
        self.write("docs/features/F01-a.md", FEATURE.replace("REQ-001", "REQ-001, REQ-002"))
        self.assert_problem("REQ-002 does not list F01")

    def test_requirement_without_specification(self):
        self.write("docs/requirements.md", REQUIREMENTS.replace("F01", "F01, F02"))
        self.assert_problem("points to F02, which has no specification")

    def test_uncovered_requirement(self):
        self.write("docs/requirements.md", REQUIREMENTS + "| REQ-003 | c | r | 必須 | - |\n")
        self.assert_problem("REQ-003 is not covered")

    def test_duplicate_requirement(self):
        self.write("docs/requirements.md", REQUIREMENTS + "| REQ-001 | c | r | 必須 | F01 |\n")
        self.assert_problem("REQ-001 is defined twice")

    def test_requirement_without_a_reason(self):
        self.write("docs/requirements.md", REQUIREMENTS + "| REQ-003 | c | | 必須 | 手引き |\n")
        self.assert_problem("REQ-003 has no reason")

    def test_withdrawn_requirement_needs_no_feature(self):
        self.write("docs/requirements.md", REQUIREMENTS + "| REQ-003 | c | r | 取り下げ | - |\n")
        self.assertEqual(check(self.root), [])

    def test_unknown_state(self):
        self.write("docs/features/F01-a.md", FEATURE.replace("未着手", "たぶん完了"))
        self.assert_problem("状態 must be one of")

    def test_done_needs_a_test(self):
        self.write("docs/features/F01-a.md", FEATURE.replace("未着手", "完了"))
        self.write("docs/STATUS.md", STATUS.replace("未着手", "完了"))
        self.assert_problem("完了 needs at least one test file")

    def test_tests_of_the_dashboard(self):
        self.write("docs/features/F01-a.md", FEATURE.replace("なし", "`web/src/a.test.ts`"))
        self.assert_problem("web/src/a.test.ts does not exist")
        self.write("web/src/a.test.ts", "")
        self.assertEqual(check(self.root), [])

    def finish(self, conditions, test):
        done = FEATURE.replace("未着手", "完了").replace("なし", "`tests/test_a.py`")
        self.write("docs/features/F01-a.md", f"{done}\n| 番号 | 条件 | 要求 |\n|---|---|---|\n{conditions}")
        self.write("docs/STATUS.md", STATUS.replace("未着手", "完了"))
        self.write("tests/test_a.py", test)

    def test_done_with_a_test_passes(self):
        self.finish("| F01-1 | a | REQ-001 |\n| F01-2 | b | REQ-001 |\n", '"""F01-1"""\ndef test_f01_2_b(): pass')
        self.assertEqual(check(self.root), [])
        (self.root / "tests/test_a.py").unlink()
        self.assert_problem("tests/test_a.py does not exist")

    def test_done_needs_a_condition(self):
        self.finish("", "")
        self.assert_problem("完了 needs at least one acceptance condition")

    def test_condition_that_no_test_names(self):
        self.finish("| F01-1 | a | REQ-001 |\n", "def test_f01_10_a(): pass")
        self.assertEqual(
            check(self.root),
            [
                "tests/test_a.py: F01-10 is not defined in any specification",
                "F01: no test of this feature names F01-1",
            ],
        )

    def test_condition_of_an_unfinished_feature_needs_no_test(self):
        self.write("docs/features/F01-a.md", FEATURE + "\n| 番号 | 条件 | 要求 |\n|---|---|---|\n| F01-1 | a | REQ-001 |\n")
        self.assertEqual(check(self.root), [])

    def test_requirement_without_a_condition(self):
        self.write("docs/requirements.md", REQUIREMENTS.replace("手引き", "F01"))
        self.finish("| F01-1 | a | REQ-001 |\n", "# F01-1")
        self.write("docs/features/F01-a.md", (self.root / "docs/features/F01-a.md").read_text(encoding="utf-8")
                   .replace("対応する要求 | REQ-001", "対応する要求 | REQ-001, REQ-002"))  # fmt: skip
        self.assertEqual(check(self.root), ["F01: no acceptance condition is for REQ-002"])

    def test_condition_without_the_right_requirement(self):
        self.finish("| F01-1 | a | REQ-001 |\n| F01-2 | b | - |\n| F01-3 | c | REQ-002 |\n", "# F01-1, F01-2, F01-3")
        self.assertEqual(
            check(self.root),
            ["F01: F01-2 names no requirement", "F01: F01-3 names REQ-002, which is missing from 対応する要求"],
        )

    def test_wrong_condition_numbers(self):
        self.finish("| F01-1 | a | REQ-001 |\n| F01-1 | b | REQ-001 |\n| F02-1 | c | REQ-001 |\n", "# F01-1, F02-1")
        self.assert_problem("F01-1 is defined twice")
        self.assert_problem("F02-1 belongs to another feature")

    def test_status_disagrees(self):
        self.write("docs/STATUS.md", STATUS.replace("未着手", "作業中"))
        self.assert_problem("STATUS.md: F01 is '作業中'")

    def test_source_file_missing_from_the_architecture(self):
        for name in ("host/zri/__init__.py", "host/zri/boot.py", "target/src/sent.c"):
            self.write(name, "")
        self.assertEqual(check(self.root), [])
        self.write("host/zri/oot.py", "")
        self.write("target/src/new.c", "")
        self.assertEqual(
            check(self.root),
            [
                "architecture.md: host/zri/oot.py is not in the diagrams",
                "architecture.md: target/src/new.c is not in the diagrams",
            ],
        )

    def test_broken_link(self):
        self.write("README.md", "[a](docs/none.md) [b](https://example.com) `[c](x.md)`")
        problems = check(self.root)
        self.assertEqual(problems, ["README.md: broken link docs/none.md"])


if __name__ == "__main__":
    unittest.main()
