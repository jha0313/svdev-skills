# intent-interview

영상 편집, 썸네일, 디자인, 글처럼 **결과가 취향에 달린 큰 일**을 시작하기 전에, 무엇을 원하는지 먼저 물어 `intent.md` 한 장으로 확정하는 스킬이에요. 성공 기준이 분명한 수정에는 쓰지 않아요.

1. **의도:** 추천을 먼저 보여 주고 예·아니오로 답을 받아요.
2. **스펙:** 목표, 입력, 산출물, 검사, 결과 보는 곳을 한 줄씩 확인해요.
3. **리뷰:** 다른 회사 모델이 빠진 것과 부딪히는 것을 찾아요.
4. **시작:** 마지막으로 시작해도 되는지 물어요.

단계를 넘어가도 되는지는 스크립트가 `intent.md`를 읽고 판정해요.

## 설치

```bash
npx skills add jha0313/svdev-skills --skill intent-interview --skill codex-review
```

3단계가 [codex-review](../codex-review/README.md)를 쓰므로 함께 설치해요. 그래서 Python 3.11 이상과 로그인된 Codex CLI가 필요해요. Codex에서 이 스킬을 쓰면 3단계는 Claude Code CLI로 리뷰를 받아요.

이렇게 말해요: `새 영상 편집 맡길 건데 의도부터 물어봐 줘`

## 시험

```bash
python3 -I intent-interview/tests/run_tests.py
```

판정 스크립트만 시험해요. 이 인터뷰가 결과물을 더 좋게 하는지는 아직 재지 않았어요.
