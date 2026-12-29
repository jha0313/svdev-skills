#!/usr/bin/env python3
"""Exercise the checker through its command line."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/check.py"
FIXTURES = json.loads((ROOT / "tests/fixtures.json").read_text(encoding="utf-8"))


def check(*args, draft=""):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        input=draft.encode("utf-8"), capture_output=True, check=False,
    )


class CheckerTests(unittest.TestCase):
    def assert_hits(self, result, *hits):
        self.assertEqual(result.returncode, int(bool(hits)), result.stderr)
        self.assertEqual(result.stdout.decode("utf-8").splitlines(), list(hits))
        self.assertEqual(result.stderr, b"")

    def test_before_and_after_fixtures(self):
        hits = {
            "script": "2:51: double-passive: 되어집니다",
            "report": "1:9: regarding: 과 관련하여",
            "description": "1:50: about: 에 대해",
        }
        for name, expected in hits.items():
            with self.subTest(fixture=name):
                self.assert_hits(check("-", draft=FIXTURES[name]["before"]), expected)
                self.assert_hits(check("-", draft=FIXTURES[name]["after"]))

    def test_lists_each_match_in_reading_order(self):
        self.assert_hits(
            check(draft="도구를 통해 자료에 기반한 글에 대해 얘기해요.\n규칙에 의해서 처리되었어요.\n전례 없는 효율과 귀추가 주목되는 소식"),
            "1:3: via: 를 통해",
            "1:10: based-on: 에 기반한",
            "1:17: about: 에 대해",
            "2:3: by-agent: 에 의해서",
            "3:1: stock-praise: 전례 없는",
            "3:11: stock-ending: 귀추가 주목",
        )

    def test_fences_inline_code_and_url_keep_columns(self):
        draft = (
            "```txt\n에 대해\n```\n"
            "  ~~~~example\n~~~\n에 대해\n  ~~~~\n"
            "``에 대해 ` 예`` [문서](https://example.com/되어집니다) 자료에 대해\n"
            "바로 `전례 없는` 전례 없는\n"
            "[문서](https://example.com/)에 대해 얘기해요."
        )
        self.assert_hits(
            check(draft=draft),
            "8:48: about: 에 대해",
            "9:12: stock-praise: 전례 없는",
            "10:27: about: 에 대해",
        )

    def test_matches_neither_substrings_nor_across_code(self):
        self.assert_hits(check(draft="자료에 대해석해요. 도구를 `CI` 통해요. 처리가 완료되어 지금부터 볼 수 있어요. 획기적인 변화예요."))

    def test_reads_bom_and_crlf_from_file_without_modifying_it(self):
        raw = "\ufeff첫 줄\r\n자료에 대해 얘기해요.\r\n".encode("utf-8")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "draft.txt"
            path.write_bytes(raw)
            self.assert_hits(check(str(path)), "2:3: about: 에 대해")
            self.assertEqual(path.read_bytes(), raw)

    def test_input_error_has_its_own_exit_code(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "invalid.txt"
            path.write_bytes(b"\xff")
            for target in (path, path.with_name("missing.txt")):
                with self.subTest(target=target.name):
                    result = check(str(target))
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(result.stdout, b"")
                    self.assertTrue(result.stderr.startswith(b"check.py:"))

    def test_empty_input_has_no_hits(self):
        self.assert_hits(check())


if __name__ == "__main__":
    unittest.main(verbosity=2)
