# svdev-humanizer

이미 쓴 한국어 초안에서 번역투와 뻣뻣한 표현을 덜고 실밸개발자 말투(해요체, 짧은 문장)로 다듬는 스킬이에요. 뜻, 숫자, 조건은 그대로 둬요.

- **글 모드:** 설명란, 업무 보고, 화면 문구, 메일, 카톡
- **말 모드:** YouTube 대본, 스피커 노트. 소리 내어 읽는 호흡에 맞춰요.

## 설치

```bash
npx skills add jha0313/svdev-skills --skill svdev-humanizer
```

이렇게 말해요: `이 대본 번역투 좀 빼고 자연스럽게 읽히게 다듬어 줘`

말투를 바꾸고 싶으면 [편집 가이드](references/voice.md)를 본인 말투로 고쳐 쓰세요.

## 검사기만 쓰기

```bash
python3 svdev-humanizer/scripts/check.py draft.md
```

손볼 만한 표현의 줄, 열, 규칙 이름을 보여 줘요. 파일은 고치지 않아요. 후보일 뿐이라서, 고칠지는 문맥을 보고 정해요.

## 시험

```bash
python3 svdev-humanizer/tests/run_tests.py
```

검사기의 동작만 시험해요. 다듬은 글이 더 잘 읽히는지는 아직 재지 않았어요.

참고한 원본과 고지는 [NOTICE](NOTICE)에 있어요.
