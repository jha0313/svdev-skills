#!/usr/bin/env python3
"""intent.py의 명령과 커밋된 fixture를 격리된 임시 폴더에서 검사한다."""

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
SCRIPT = SKILL / "scripts" / "intent.py"
FIXTURES = SKILL / "evals" / "fixtures"
CONFIRMED = (FIXTURES / "confirmed" / "intent.md").read_text(encoding="utf-8")
SPEC = """## 스펙
- 목표: 3화의 첫 30초 이탈을 줄인다
- 입력: 원본 영상과 자막 초안
- 산출물: 편집한 영상 한 편
- 검사: 첫 30초에 결과 화면과 첫 문장이 나온다
- 결과 보는 곳: 작업 폴더의 미리보기
## 스펙 확인
- 목표: 예
- 입력: 예
- 산출물: 예
- 검사: 예
- 결과 보는 곳: 예
"""
START = """## 다른 계열 리뷰
- 리뷰: review.md · 스펙 {fingerprint} · 막음 0
## 작업 시작
- 답: 예
  출처: 사용자 "응, 이 스펙대로 시작해"
  스펙: {fingerprint}
"""
REVIEW_MISSING = "다른 계열 리뷰 (리뷰 파일 끝의 판정 줄과 스펙 지문·막음 0)"
STALE = "작업 시작 (지금 스펙 {}에 받은 답: 예전 답·출처·스펙을 지우고 다시 묻기)"


class IntentCLI(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.directory = Path(folder.name)
        self.file = self.directory / "intent.md"

    def call(self, command, *args, file=None, code=0):
        result = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), command, str(file or self.file), *args],
            cwd=self.directory, capture_output=True, encoding="utf-8", timeout=10,
        )
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        if code == 2:
            self.assertIn("형식 오류", result.stderr)
        return result.stdout.splitlines()

    def write(self, document):
        self.file.write_text(document, encoding="utf-8")

    def fingerprint(self):
        return re.search(r"지문 ([0-9a-f]{8})", self.call("next")[0])[1]

    def write_started(self, document=None):
        """next가 알려 준 지문으로 리뷰 파일·리뷰 줄·시작 답을 채운다. 리뷰 파일은 intent.md 옆에 둔다."""
        base = document or CONFIRMED + SPEC
        self.write(base)
        fingerprint = self.fingerprint()
        (self.directory / "review.md").write_text(
            f"5줄과 성공 기준 대조, 막는 지적 없음\n스펙 {fingerprint} · 막음 0\n", encoding="utf-8")
        self.write(base + START.format(fingerprint=fingerprint))
        return fingerprint

    def test_new_video_template(self):
        self.call("new", "--title", "데모", "--area", "video")
        document = self.file.read_text(encoding="utf-8")
        self.assertTrue(document.startswith("# 의도 · 데모\n영역: video\n"))
        self.assertEqual([line for line in document.splitlines() if line.startswith("### ")],
                         ["### 첫 30초", "### 스타일·모션·샷 구도", "### 썸네일·문구·제목"])
        self.assertEqual(document.count("- 값:\n  출처:\n"), 4)
        self.assertIn("## 스펙 확인\n- 목표:\n", document)
        self.assertIn("## 작업 시작\n- 답:\n  출처:\n", document)
        self.assertIn("목표 값·출처", self.call("check", "--stage", "intent", code=1))
        questions = self.call("next")
        self.assertTrue(questions[0].startswith("- 첫 30초:"))
        self.assertIn("빈칸: 4", questions)  # 필수 칸 3 + 목표

    def test_new_defaults_to_general(self):
        self.call("new", "--title", "원고")
        document = self.file.read_text(encoding="utf-8")
        self.assertIn("영역: general\n", document)
        self.assertIn("## 칸\n### 목표\n- 값:\n  출처:\n### 범위\n", document)
        self.assertIn("### 산출물", document)

    def test_area_missing_from_document_defaults_to_general(self):
        self.call("new", "--title", "원고")
        document = self.file.read_text(encoding="utf-8")
        baseline = self.call("check", code=1)
        self.write(document.replace("영역: general\n", ""))
        self.assertEqual(self.call("check", code=1), baseline)

    def test_new_does_not_overwrite(self):
        original = b"existing content\r\n"
        self.file.write_bytes(original)
        self.call("new", "--title", "다른 제목", "--area", "video", code=1)
        self.assertEqual(self.file.read_bytes(), original)

    def test_incomplete_fixture(self):
        path = FIXTURES / "incomplete" / "intent.md"
        missing = self.call("check", file=path, code=1)
        self.assertEqual(missing, self.call("check", "--stage", "intent", file=path, code=1))
        self.assertEqual(missing, [
            "스타일·모션·샷 구도 값·출처",
            "열린 질문: 얼굴을 오른쪽 칸에 계속 둘지 전체 화면으로 바꿀지",
            "의도 확인 (답 예와 사용자 인용 출처)",
        ])
        self.assertIn("빈칸: 2", self.call("next", file=path))

    def test_confirmed_fixture(self):
        path = FIXTURES / "confirmed" / "intent.md"
        self.assertEqual(self.call("check", "--stage", "intent", file=path), [])
        missing = self.call("check", "--stage", "spec", file=path, code=1)
        self.assertEqual(len(missing), 10)
        self.assertIn("스펙 결과 보는 곳 값", missing)
        self.assertIn("스펙 확인 결과 보는 곳 (답 예)", missing)

    def test_intent_requires_each_value_and_its_source(self):
        for source in ("", "추천", "추천 → 아니오", '사용자 " "', "사용자 말"):
            with self.subTest(source=source):
                self.write(CONFIRMED.replace("추천 → 예", source))
                self.assertEqual(self.call("check", "--stage", "intent", code=1), ["첫 30초 출처"])

    def test_intent_requires_rules_and_success_criteria(self):
        self.write(CONFIRMED.replace("- 배경 음악을 말소리보다 크게 두지 않는다", "-")
                   .replace("- 첫 30초 유지율이 지난 화보다 높다", "-"))
        self.assertEqual(self.call("check", "--stage", "intent", code=1), ["하지 말 것", "성공 기준"])

    def test_conflict_prevents_intent_confirmation(self):
        self.write(CONFIRMED.replace("## 부딪힘\n(없음)", "## 부딪힘\n- 첫 장면에 대한 답이 서로 다름"))
        self.assertEqual(self.call("check", "--stage", "intent", code=1),
                         ["부딪힘: 첫 장면에 대한 답이 서로 다름"])

    def test_confirmation_requires_explicit_yes_with_user_quote(self):
        for change in (("- 답: 예", "- 답: 아니오"), ('사용자 "응 이게 내가 원하는 거야"', "추천 → 예")):
            with self.subTest(change=change):
                self.write(CONFIRMED.replace(*change))
                self.assertIn("의도 확인 (답 예와 사용자 인용 출처)", self.call("check", "--stage", "intent", code=1))

    def test_spec_passes_without_review_or_start(self):
        self.write(CONFIRMED + SPEC)
        self.assertEqual(self.call("check", "--stage", "spec"), [])
        self.assertEqual(self.call("check", code=1), [
            REVIEW_MISSING, "작업 시작 (답 예와 사용자 인용 출처)",
        ])
        self.assertRegex(self.call("next")[0], r"^- 다른 계열 리뷰: 지문 ([0-9a-f]{8})을 넘겨 리뷰를 받고, 리뷰 파일 끝에 "
                         r"'스펙 \1 · 막음 N' 판정 줄을 남기게 하기\. 막음 0이면 '- 리뷰: <리뷰 파일> · 스펙 \1 · 막음 0'로 적기$")

    def test_spec_requires_all_five_lines_and_answers(self):
        self.write(CONFIRMED + SPEC.replace("- 입력: 원본 영상과 자막 초안", "- 입력:")
                   .replace("- 결과 보는 곳: 예", "- 결과 보는 곳: 아니오"))
        self.assertEqual(self.call("check", "--stage", "spec", code=1),
                         ["스펙 입력 값", "스펙 확인 결과 보는 곳 (답 예)"])

    def test_start_passes_explicit_and_default(self):
        self.write_started()
        self.assertEqual(self.call("check", "--stage", "start"), [])
        self.assertEqual(self.call("check"), [])
        self.assertEqual(self.call("next"), ["빈칸: 0"])

    def test_start_needs_real_review_entry_and_exact_zero(self):
        fingerprint = self.write_started()
        good = f"review.md · 스펙 {fingerprint} · 막음 0"
        outside = self.directory.parent / f"{self.directory.name}-review.md"
        outside.write_text(f"스펙 {fingerprint} · 막음 0\n", encoding="utf-8")
        self.addCleanup(outside.unlink)
        (self.directory / "empty.md").write_text("\n", encoding="utf-8")
        (self.directory / "plain.md").write_text("막는 지적 없음\n", encoding="utf-8")
        # 리뷰 r1 막음 1: '없음 · 막음 0'처럼 리뷰 파일 없이 적은 줄이 통과했다.
        # r2 참고 1: intent.md 자신·폴더 밖·빈 줄만 든 파일을 리뷰 파일로 적어도 통과했다.
        for review in ("막음 0", "없음 · 막음 0", f"없음 · 스펙 {fingerprint} · 막음 0",
                       f"review.md · 스펙 {fingerprint} · 막음 10", f"review.md · 스펙 {fingerprint} · 막음 0 미확인",
                       "review.md · 막음 0", f"empty.md · 스펙 {fingerprint} · 막음 0",
                       f"plain.md · 스펙 {fingerprint} · 막음 0", f"intent.md · 스펙 {fingerprint} · 막음 0",
                       f"../{outside.name} · 스펙 {fingerprint} · 막음 0", f"{outside} · 스펙 {fingerprint} · 막음 0",
                       f". · 스펙 {fingerprint} · 막음 0"):
            with self.subTest(review=review):
                self.write(self.file.read_text(encoding="utf-8").split("## 다른 계열 리뷰")[0]
                           + START.format(fingerprint=fingerprint).replace(good, review))
                self.assertEqual(self.call("check", "--stage", "start", code=1), [REVIEW_MISSING])
                self.assertRegex(self.call("next")[0], r"^- 다른 계열 리뷰: ")

    def test_review_verdict_is_the_last_one_and_may_be_decorated(self):
        # 리뷰 r3 막음 1: '판정: 스펙 X · 막음 0'·글머리표·굵게·두 칸 공백인 진짜 막음 0 리뷰가 막혔다.
        # r3 참고 1: 마지막 판정이 막음 2인데 앞쪽에 '막음 0' 줄이 있으면 통과했다. r3 참고 5: 이름에 ' · '가 든 파일.
        fingerprint = self.write_started()
        review = self.directory / "review.md"
        for text in (f"판정: 스펙 {fingerprint} · 막음 0", f"- 스펙 {fingerprint} · 막음 0", f"**스펙 {fingerprint} · 막음 0**",
                     f"`스펙 {fingerprint} · 막음 0`", f"스펙 {fingerprint} · 막음 \uff10", f"스펙 {fingerprint} · 막음 0\n본 범위: 5줄과 성공 기준", f"스펙 {fingerprint} · 막음 0 · 참고 3",
                     f"스펙 {fingerprint} · 막음 0 (2026-12-09)", f"스펙 {fingerprint} · 막음 0 · head 0fed18a",
f"스펙  {fingerprint}  ·  막음  0", f"\ufeff스펙 {fingerprint} · 막음 0\r\n",
                     f"r1 판정: 스펙 {fingerprint} · 막음 2\n고친 뒤 판정: 스펙 {fingerprint} · 막음 0"):
            with self.subTest(text=text):
                review.write_text(text, encoding="utf-8")
                self.assertEqual(self.call("check"), [])
        # r4 참고 1: 로그 앞쪽 프롬프트의 '스펙 X · 막음 0' 뒤에 다른 꼴의 실제 판정이 오면 통과했다.
        for text in (f"예: 스펙 {fingerprint} · 막음 0 형식으로 적는다\n판정: 스펙 {fingerprint} · 막음 2",
                     f"막는 지적이 없으면 `스펙 {fingerprint} · 막음 0`이라고 적기\n판정: 막음 1 · 스펙 {fingerprint}",
                     f"판정: 스펙 {fingerprint} · 막음 0 → 1 (다시 보니 하나 남음)",
                     f"스펙 {fingerprint} · 막음 0\n답: 스펙 {fingerprint} · 막음: 1", f"스펙 {fingerprint} · 막음 01",
                     f"막는 지적이 없으면 스펙 {fingerprint} · 막음 0\n- 막음: 입력 줄이 비었다\n막는 지적 1개",
                     f"판정: 스펙 {fingerprint} · 막음 10", "판정: 스펙 00000000 · 막음 0",
                     f"예시: 스펙 {fingerprint} · 막음 0\n최종 판정: 검토 보류", f"스펙 {fingerprint} · 막음 0 미확인",
                     f"스펙 {fingerprint} · 막음 0\n철회", f"스펙 {fingerprint} · 막음 0 아님"):
            with self.subTest(text=text):
                review.write_text(text, encoding="utf-8")
                self.assertEqual(self.call("check", code=1), [REVIEW_MISSING])
        spaced = self.directory / "r · 1.md"
        spaced.write_text(f"스펙 {fingerprint} · 막음 0", encoding="utf-8")
        self.write(self.file.read_text(encoding="utf-8").replace("- 리뷰: review.md ·", "- 리뷰: r · 1.md ·"))
        self.assertEqual(self.call("check"), [])

    def test_review_goes_stale_when_spec_changes_after_review(self):
        # 리뷰 r1 참고 3: 리뷰 뒤 스펙을 바꿔도 예전 리뷰로 통과했다.
        # r2 막음 1: 바꾼 뒤 예전 리뷰 파일에 next가 준 새 지문만 붙여도 통과했다. r2 참고 2: 예전 시작 답도 통과했다.
        old = self.write_started()
        self.assertEqual(self.call("check"), [])
        changed = self.file.read_text(encoding="utf-8").replace("- 산출물: 편집한 영상 한 편", "- 산출물: 쇼츠 세 편")
        self.write(changed)
        new = self.fingerprint()
        self.assertNotEqual(old, new)
        self.assertEqual(self.call("check", code=1), [REVIEW_MISSING, STALE.format(new)])
        self.write(changed.replace(f"review.md · 스펙 {old}", f"review.md · 스펙 {new}"))
        self.assertEqual(self.call("check", code=1), [REVIEW_MISSING, STALE.format(new)])
        (self.directory / "review2.md").write_text(f"다시 봄\n스펙 {new} · 막음 0\n", encoding="utf-8")
        self.write(changed.replace(f"review.md · 스펙 {old}", f"review2.md · 스펙 {new}"))
        self.assertEqual(self.call("check", code=1), [STALE.format(new)])
        self.assertEqual(self.call("next"), [f"- 작업 시작: 이 스펙대로 시작할까요? · 예전 시작 답은 지우고 새로 받은 답과 함께 '스펙: {new}' 적기",
                                             "빈칸: 0"])
        self.write(changed.replace(f"review.md · 스펙 {old}", f"review2.md · 스펙 {new}")
                   .replace(f"  스펙: {old}", f"  스펙: {new}"))
        self.assertEqual(self.call("check"), [])

    def test_start_answer_must_not_reuse_intent_confirmation(self):
        # 리뷰 r1 막음 2: 의도 확인의 원문을 작업 시작 출처로 다시 써도 통과했다.
        # r2 막음 2: 한 글자만 바꾼 재사용은 통과하고, 두 질문에 같은 짧은 답("응")은 막혔다.
        self.write_started()
        text = self.file.read_text(encoding="utf-8")
        intent_quote = text.split("## 의도 확인")[1].split('사용자 "')[1].split('"')[0]
        for quote in (intent_quote, intent_quote + ".", intent_quote + " ", intent_quote + "\u200b",
                      intent_quote.replace(" ", "\u00a0"), intent_quote.replace(" ", "  ")):
            with self.subTest(quote=quote):
                self.write(text.replace('사용자 "응, 이 스펙대로 시작해"', f'사용자 "{quote}"'))
                self.assertEqual(self.call("check", code=1), ["작업 시작 (의도 확인과 다른 사용자 답)"])
                self.assertIn("의도 확인과 다른 답으로 받기", self.call("next")[0])
        for short in ("응", "예", "네!", "ㅇㅇ"):
            with self.subTest(short=short):
                self.write(text.replace(f'사용자 "{intent_quote}"', f'사용자 "{short}"')
                           .replace('사용자 "응, 이 스펙대로 시작해"', f'사용자 "{short}"'))
                self.assertEqual(self.call("check"), [])

    def test_quote_must_hold_visible_text_and_line_separator_is_kept(self):
        # 리뷰 참고 5·6: 따옴표·보이지 않는 글자만 든 인용이 통과했고, U+2028이 든 원문은 형식 오류가 났다.
        source = CONFIRMED.split("## 의도 확인")[1].split("출처:")[1].split("\n")[0].strip()
        for quote in ('사용자 """', '사용자 "\u200b"', '사용자 " "', '사용자 "\u3164"', '사용자 "\u2800"',
                      '사용자 "\u0301"', '사용자 "\x01"', '사용자 "\ue000"', '사용자 "\ufffc"'):
            with self.subTest(quote=quote):
                self.write(CONFIRMED.replace(source, quote))
                self.assertIn("의도 확인 (답 예와 사용자 인용 출처)", self.call("check", "--stage", "intent", code=1))
        self.write(CONFIRMED.replace(source, '사용자 "맞아\u2028이대로"'))
        self.assertEqual(self.call("check", "--stage", "intent"), [])

    def test_placeholder_value_and_rule_are_blank(self):
        # 리뷰 참고 5: '- 값: (없음)'과 하지 말 것 '- 없음'이 통과했다.
        first_value = CONFIRMED.split("## 목표")[1].split("- 값:")[1].split("\n")[0]
        for placeholder in ("(없음)", "없음", "-"):
            with self.subTest(placeholder=placeholder):
                self.write(CONFIRMED.replace(f"- 값:{first_value}", f"- 값: {placeholder}", 1))
                self.assertIn("목표 값", self.call("check", "--stage", "intent", code=1))
        for placeholder in ("(없음)", "-"):
            with self.subTest(spec=placeholder):
                self.write(CONFIRMED + SPEC.replace("- 입력: 원본 영상과 자막 초안", f"- 입력: {placeholder}"))
                self.assertEqual(self.call("check", "--stage", "spec", code=1), ["스펙 입력 값"])
        rule = CONFIRMED.split("## 하지 말 것\n")[1].split("\n")[0]
        self.write(CONFIRMED.replace(rule, "- 없음"))
        self.assertIn("하지 말 것", self.call("check", "--stage", "intent", code=1))

    def test_start_needs_separate_yes_and_source(self):
        fingerprint = self.write_started()
        self.write(self.file.read_text(encoding="utf-8").replace('사용자 "응, 이 스펙대로 시작해"', ""))
        self.assertEqual(self.call("check", code=1), ["작업 시작 (답 예와 사용자 인용 출처)"])
        self.assertEqual(self.call("next"), [
            f"- 작업 시작: 이 스펙대로 시작할까요? · 예전 시작 답은 지우고 새로 받은 답과 함께 '스펙: {fingerprint}' 적기", "빈칸: 0"])

    def test_next_caps_questions_and_respects_area_order_and_board_threshold(self):
        self.call("new", "--title", "데모", "--area", "video")
        template = self.file.read_text(encoding="utf-8")
        blocks = template.split("### ")
        last, rest = blocks[-1].split("## 하지 말 것", 1)
        # 문서의 칸 순서를 바꿔도 JSON에 정의된 질문 순서는 유지한다.
        template = "### ".join([blocks[0], last, blocks[2], blocks[1]]) + "## 하지 말 것" + rest
        expected_order = ["첫 30초", "스타일·모션·샷 구도", "썸네일·문구·제목", "열린 질문"]
        for extra, board in ((1, []), (2, ["보드 제안"])):  # 빈칸 = 필수 칸 3 + 목표 1 + 열린 질문
            with self.subTest(extra=extra):
                opened = "\n".join(f"- 추가 질문 {i}" for i in range(extra))
                self.write(template.replace("## 열린 질문\n(없음)", "## 열린 질문\n" + opened))
                output = self.call("next")
                self.assertEqual([line[2:].split(":", 1)[0] for line in output[:4]], expected_order)
                self.assertEqual(output[4:], [f"빈칸: {4 + extra}", *board])

    def test_malformed_document_returns_two(self):
        documents = (
            "# 다른 문서\n",
            CONFIRMED.replace("영역: video", "영역: ../video"),
            CONFIRMED.replace("영역: video", "영역: unknown"),
            CONFIRMED + "## 목표\n- 값: 중복\n",
            CONFIRMED.replace("- 답: 예", "- 답 예"),
            CONFIRMED.replace("- 답: 예", "- 답: 예\n- 답: 아니오"),
            CONFIRMED.replace("## 열린 질문\n(없음)", "## 열린 질문\n(없음)\n- 질문"),
        )
        for document in documents:
            with self.subTest(document=document):
                self.write(document)
                self.call("check", code=2)
                self.call("next", code=2)

    def test_no_output_file_on_invalid_new(self):
        self.call("new", "--title", "두\n줄", code=2)
        self.call("new", "--title", "데모", "--area", "../video", code=2)
        self.assertFalse(self.file.exists())

    def test_area_questions_and_recommendation_basis(self):
        for name, expected in (("video", 3), ("general", 3)):
            with self.subTest(area=name):
                slots = json.loads((SKILL / "areas" / f"{name}.json").read_text(encoding="utf-8"))["required"]
                self.assertEqual(len({slot["name"] for slot in slots}), expected)
                for slot in slots:
                    self.assertIn(len(slot["questions"]), (2, 3))
                    self.assertTrue(all(question.endswith("?") for question in slot["questions"]))
                    # 추천을 먼저 보인다. 기록이 없어도 기본 추천이 있어야 한다.
                    self.assertTrue(slot["default_recommendation"].strip())
                    self.assertIn("기본값", slot["recommendation_basis"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
