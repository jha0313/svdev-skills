"""compare·버전·데모 복사·기준 검증의 CLI 계약. 모델 호출은 없다."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import core
import discovery
import evaluate

FIXTURES = Path(__file__).parent / "fixtures"
# prepare가 기록하는 형식(core.digest)과 같은 값
SHA = core.digest("criteria")


def cli(script, *args):
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPTS / script), *map(str, args)],
        text=True,
        capture_output=True,
    )


class ContractTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()

    def tearDown(self):
        self.tmp.cleanup()

    def run_dir(self, name, **manifest):
        run = self.root / name
        run.mkdir()
        criteria = core.read_data(FIXTURES / "basic.yaml")
        criteria.pop("analysis")
        results = [
            {
                "case_id": c["id"],
                "category": c["category"],
                "status": "graded",
                "verdict": "PASS",
                "score": 5,
            }
            for c in criteria["test_cases"]
        ]
        core.write_json(run / "criteria.yaml", criteria)
        for c in criteria["test_cases"]:
            core.write_json(run / "cases" / c["id"] / "metadata.json", {})
            core.write_json(run / "cases" / c["id"] / "tool_calls.json", [])
        core.write_json(
            run / "summary.json",
            {
                "run_id": name,
                "results": results,
                "total": len(results),
                "passed": len(results),
                "pass_rate": 1.0,
                "duration_seconds": 1,
                "cost_usd": None,
                "dimensions": {},
                "tokens": {},
            },
        )
        core.write_json(
            run / "manifest.json",
            {
                "criteria_hash": SHA,
                "evaluator_hash": "e1",
                "skill": {"name": "demo", "revision": None, "skill_hash": name},
                "options": {"judge_rounds": 1, "concurrency": 1},
                "dependencies": {},
                **manifest,
            },
        )
        return run

    def compare(self, a, b, *extra):
        return cli("evaluate.py", "compare", a, b, *extra)

    def test_compare_html_without_git_revision(self):
        out = self.root / "compare.html"
        done = self.compare(self.run_dir("a"), self.run_dir("b"), "--output", out)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("git 없음", out.read_text())

    def test_compare_refuses_different_criteria(self):
        done = self.compare(
            self.run_dir("a"), self.run_dir("c", criteria_hash=core.digest("other"))
        )
        self.assertEqual(done.returncode, 2, done.stderr)

    def test_compare_accepts_only_a_generated_criteria_hash(self):
        good = self.run_dir("good")
        absent = object()
        invalid = {
            "absent": absent,
            "null": None,
            "empty": "",
            "blank": "   ",
            "leading-space": " " + SHA,
            "trailing-space": SHA + " ",
            "trailing-newline": SHA + "\n",
            "leading-newline": "\n" + SHA,
            "63": SHA[:63],
            "65": SHA + "0",
            "non-hex": "g" * 64,
            "upper": SHA.upper(),
            "int": 1,
            "bool": True,
            "list": [SHA],
            "dict": {"sha": SHA},
        }
        for name, value in invalid.items():
            bad = self.run_dir(f"bad-{name}")
            manifest = core.read_data(bad / "manifest.json")
            if value is absent:
                del manifest["criteria_hash"]
            else:
                manifest["criteria_hash"] = value
            core.write_json(bad / "manifest.json", manifest)
            for side, (a, b) in enumerate(((bad, good), (good, bad), (bad, bad))):
                out = self.root / f"out-{name}-{side}.html"
                for entry, done in (
                    ("json", self.compare(a, b)),
                    ("html", self.compare(a, b, "--output", out)),
                    ("direct", cli("compare_report.py", a, b, "--out", out)),
                ):
                    with self.subTest(value=name, side=side, entry=entry):
                        self.assertNotEqual(done.returncode, 0, done.stdout)
                        self.assertIn("기준", done.stderr)
                        self.assertNotIn("Traceback", done.stderr)
                        self.assertFalse(out.exists())

    def test_compare_refuses_different_evaluator_on_both_entrypoints(self):
        a, d = self.run_dir("a"), self.run_dir("d", evaluator_hash="e2")
        out = self.root / "compare.html"
        for done in (
            self.compare(a, d),
            self.compare(a, d, "--output", out),
            cli("compare_report.py", a, d, "--out", out),
        ):
            self.assertNotEqual(done.returncode, 0, done.stdout)
            self.assertIn("evaluator", done.stderr)
        self.assertFalse(out.exists())

    def test_html_report_refuses_binary_grading(self):
        a, b = self.run_dir("a"), self.run_dir("b")
        summary = core.read_data(b / "summary.json")
        core.write_json(b / "summary.json", {**summary, "grading": "binary"})
        out = self.root / "compare.html"
        for done in (
            self.compare(a, b, "--output", out),
            cli("compare_report.py", a, b, "--out", out),
        ):
            self.assertNotEqual(done.returncode, 0, done.stdout)
            self.assertIn("--binary", done.stderr)
            self.assertNotIn("Traceback", done.stderr)
        self.assertFalse(out.exists())
        self.assertEqual(self.compare(a, b).returncode, 0)

    def test_compare_passes_notes_to_the_report(self):
        notes = self.root / "notes.md"
        notes.write_text("## 결론\n메모-전달-확인\n")
        out = self.root / "compare.html"
        a, b = self.run_dir("a"), self.run_dir("b")
        done = self.compare(a, b, "--output", out, "--notes", notes)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("메모-전달-확인", out.read_text())
        self.assertEqual(self.compare(a, b, "--notes", notes).returncode, 2)

    def test_version_matches_skill_metadata(self):
        text = (SCRIPTS.parent / "SKILL.md").read_text()
        meta = yaml.safe_load(text.split("---")[1])["metadata"]
        self.assertEqual(core.VERSION, meta["version"])

    def test_copy_demo_creates_new_folder_outside_plugin(self):
        plugin = self.root / "plugin"
        source = plugin / "skills/demo"
        source.mkdir(parents=True)
        (plugin / ".claude-plugin").mkdir()
        (plugin / ".claude-plugin/plugin.json").write_text('{"name": "p"}')
        (source / "SKILL.md").write_text("---\nname: demo\ndescription: d\n---\n")
        dest = self.root / "work/demo"
        done = cli("evaluate.py", "copy-demo", source, dest)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(
            (dest / "SKILL.md").read_bytes(), (source / "SKILL.md").read_bytes()
        )
        self.assertIsNone(discovery.discover(str(dest))["plugin_root"])
        for bad in (dest, plugin / "copy", source / "copy"):
            with self.subTest(bad=bad):
                done = cli("evaluate.py", "copy-demo", source, bad)
                self.assertEqual(done.returncode, 2, done.stderr)
        self.assertFalse((plugin / "copy").exists())

    def test_compare_never_overwrites_an_existing_file(self):
        a, b = self.run_dir("a"), self.run_dir("b")
        notes = self.root / "notes.md"
        notes.write_text("## 결론\n원본\n")
        mine = self.root / "mine.html"
        mine.write_text("사용자 파일")
        link = self.root / "link.html"
        link.symlink_to(self.root / "not-yet")
        for target in (notes, a / "manifest.json", b / "summary.json", mine, link):
            before = target.read_bytes() if target.exists() else None
            for done in (
                self.compare(a, b, "--notes", notes, "--output", target),
                cli("compare_report.py", a, b, "--notes", notes, "--out", target),
            ):
                with self.subTest(target=target.name):
                    self.assertNotEqual(done.returncode, 0, done.stdout)
                    after = target.read_bytes() if target.exists() else None
                    self.assertEqual(after, before)

    def test_regrade_of_an_old_version_run_can_be_resumed(self):
        from unittest.mock import patch

        source = self.root / "old"
        source.mkdir()
        criteria = core.read_data(FIXTURES / "basic.yaml")
        analysis = criteria.pop("analysis")
        options = {"mode": "basic", "binary": False}
        core.write_json(source / "criteria.yaml", criteria)
        core.write_json(source / "analysis.json", analysis)
        core.write_json(
            source / "manifest.json",
            {
                "run_id": "old",
                "evaluator_version": "1.0.0",
                "criteria_hash": core.digest(criteria),
                "options": options,
                "options_hash": core.digest(options),
                "analysis": analysis,
                "behavior_hash": core.digest(analysis),
                "evaluator_hash": "old-hash",
                "cases": {},
                "skill": {
                    "installed_path": str(FIXTURES / "observatory-greeting"),
                    "skill_hash": discovery.snapshot_hash(
                        FIXTURES / "observatory-greeting"
                    ),
                    "snapshot_path": str(FIXTURES / "observatory-greeting"),
                    "snapshot_hash": discovery.snapshot_hash(
                        FIXTURES / "observatory-greeting"
                    ),
                },
            },
        )
        args = evaluate.parse_args(
            ["--regrade", str(source), "--output", str(self.root / "new")]
        )
        with patch.object(evaluate, "check_dependencies", return_value={}):
            run, manifest, _, _ = evaluate.regrade(args)
        self.assertEqual(manifest["evaluator_version"], core.VERSION)
        self.assertEqual(
            manifest["evaluator_hash"], discovery.snapshot_hash(evaluate.ROOT)
        )
        _, resumed, _, _ = evaluate.resume(evaluate.parse_args(["--resume", str(run)]))
        self.assertEqual(resumed["run_id"], manifest["run_id"])

    def demo(self):
        source = self.root / "demo-source"
        source.mkdir()
        (source / "SKILL.md").write_text("---\nname: demo\ndescription: d\n---\n")
        return source

    def test_copy_demo_keeps_a_file_created_during_the_copy(self):
        from unittest.mock import patch

        source, dest = self.demo(), self.root / "dest"
        real = Path.exists

        def appear_after_check(path):
            found = real(path)
            if path == dest and not found:
                dest.mkdir()
                (dest / "SKILL.md").write_text("user data")
            return found

        with patch.object(Path, "exists", appear_after_check):
            with self.assertRaises(core.EvalError):
                discovery.copy_demo(source, dest)
        self.assertEqual((dest / "SKILL.md").read_text(), "user data")

    def test_copy_demo_refuses_a_source_that_is_a_plugin(self):
        source = self.demo()
        (source / ".claude-plugin").mkdir()
        (source / ".claude-plugin/plugin.json").write_text('{"name": "p"}')
        with self.assertRaises(core.EvalError):
            discovery.copy_demo(source, self.root / "dest")
        self.assertFalse((self.root / "dest").exists())

    def events_of(self, *argv):
        """실제 CLI main을 mock 모델로 돌려 안내(stderr)와 모델 호출의 순서를 돌려준다."""
        import contextlib
        import io
        from unittest.mock import patch

        events = []

        class Recorder(io.StringIO):
            def write(self, text):
                if "모델 제공사" in text:
                    events.append("notice")
                return len(text)

        def model(*args, **kwargs):
            events.append("model")
            raise core.EvalError("mock")

        out = io.StringIO()
        with (
            patch.object(sys, "argv", ["evaluate.py", *map(str, argv)]),
            patch.object(evaluate, "agent_json", model),
            patch.object(evaluate, "native_execute", model),
            patch.object(evaluate, "check_dependencies", return_value={}),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(Recorder()),
            contextlib.suppress(core.EvalError),
        ):
            evaluate.main()
        self.assertNotIn("모델 제공사", out.getvalue())
        return events

    def test_notice_precedes_the_first_model_call(self):
        import shutil

        target = self.root / "skill"
        shutil.copytree(FIXTURES / "observatory-greeting", target)
        data = core.read_data(FIXTURES / "basic.yaml")
        data.pop("analysis")
        bare = self.root / "bare.yaml"
        bare.write_text(json.dumps(data))
        full = FIXTURES / "basic.yaml"
        saved = self.root / "saved"
        made = self.events_of(
            "prepare", target, "--basic", "--criteria", full, "--output", saved
        )
        self.assertNotIn("model", made)
        for name, argv in (
            ("prepare", ["prepare", target]),
            ("eval-writer", ["prepare", target, "--source", target, "--basic"]),
            ("default", [target]),
            ("quick", [target, "--quick"]),
            ("basic", [target, "--basic"]),
            ("criteria-analysis", [target, "--basic", "--criteria", bare]),
            ("criteria-execute", [target, "--basic", "--criteria", full]),
            ("resume", ["--resume", saved]),
            ("regrade", ["--regrade", saved]),
        ):
            if name != "resume":
                argv = [*argv, "--output", self.root / name]
            with self.subTest(name):
                self.assertEqual(self.events_of(*argv)[:2], ["notice", "model"])

    def test_offline_commands_print_no_model_notice(self):
        a, b = self.run_dir("a"), self.run_dir("b")
        for argv in (
            ["doctor"],
            ["validate", FIXTURES / "basic.yaml", "--basic"],
            ["compare", a, b],
            ["copy-demo", FIXTURES / "observatory-greeting", self.root / "demo"],
        ):
            with self.subTest(argv[0]):
                self.assertEqual(self.events_of(*argv), [])

    def test_compare_links_only_existing_reports(self):
        a, b = self.run_dir("a"), self.run_dir("b")
        (b / "REPORT.html").write_text("report")
        out = self.root / "out.html"
        done = self.compare(a, b, "--output", out)
        self.assertEqual(done.returncode, 0, done.stderr)
        html = out.read_text()
        self.assertNotIn("a/REPORT.html", html)
        self.assertIn("b/REPORT.html", html)

    def test_skill_docs_tell_the_user_before_reading_or_calling(self):
        """실제 SKILL.md에서 안내가 첫 대상 파일 읽기·모델 명령보다 앞인지 본다."""
        skill = SCRIPTS.parent
        start = skill.parent / "start/SKILL.md"
        docs = [
            (
                skill.parent / "eval-writer/SKILL.md",
                ("evals를 읽는다", "evaluate.py prepare"),
            ),
            (skill / "SKILL.md", ("evaluate.py TARGET", "--resume RUN_DIR")),
        ]
        if start.is_file():
            docs.append((start, ("check_runs.py", "evaluate.py")))
        for path, actions in docs:
            text = path.read_text(encoding="utf-8")
            with self.subTest(path.parent.name):
                notice = text.index("먼저 알린다")
                self.assertLess(notice, min(text.index(a) for a in actions))
                for word in ("남는", "나가", "비용"):
                    self.assertIn(word, text[: min(text.index(a) for a in actions)])

    def test_compare_report_states_only_what_was_measured(self):
        a = self.run_dir("a", options={"judge_rounds": 1, "concurrency": 1})
        b = self.run_dir("b", options={"judge_rounds": 1, "concurrency": 1})
        for run in (a, b):
            summary = core.read_data(run / "summary.json")
            core.write_json(run / "summary.json", {**summary, "dimensions": {}})
        out = self.root / "out.html"
        done = self.compare(a, b, "--output", out)
        self.assertEqual(done.returncode, 0, done.stderr)
        html = out.read_text()
        self.assertNotIn("다섯 관점", html)
        self.assertNotIn("심판 3명", html)
        self.assertIn("심판 1회", html)

    def test_validate_rejects_broken_criteria(self):
        good = FIXTURES / "basic.yaml"
        self.assertEqual(cli("evaluate.py", "validate", good, "--basic").returncode, 0)
        data = core.read_data(good)
        del data["test_cases"][0]["prompt"]
        broken = self.root / "broken.yaml"
        broken.write_text(json.dumps(data))
        self.assertNotEqual(
            cli("evaluate.py", "validate", broken, "--basic").returncode, 0
        )


if __name__ == "__main__":
    unittest.main()
