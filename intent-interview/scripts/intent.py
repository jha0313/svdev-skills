#!/usr/bin/env python3
"""의도 파일을 만들고 단계별 확정 여부와 다음에 물을 항목을 보여 준다."""

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

AREAS = Path(__file__).resolve().parent.parent / "areas"
STAGES = ("intent", "spec", "start")
SPEC = ("목표", "입력", "산출물", "검사", "결과 보는 곳")
VALUE = ("값", "출처")
ANSWER = ("답", "출처")
START = ("답", "출처", "스펙")
PLACEHOLDERS = {"(없음)", "없음", "-"}
# 화면에 아무것도 안 보이는 글자(한글 채움 글자·점자 빈칸). 인용이 이것만이면 원문이 아니다.
FILLERS = {"\u115f", "\u1160", "\u3164", "\uffa0", "\u2800", "\ufffc"}
VERDICT = re.compile(r"스펙\s*([0-9a-f]{8})\s*·\s*막음\s*(\d+)")
SECTIONS = (
    "목표", "칸", "하지 말 것", "성공 기준", "열린 질문", "부딪힘",
    "의도 확인", "스펙", "스펙 확인", "다른 계열 리뷰", "작업 시작",
)
EMPTY = "(없음)"
TITLE = "# 의도 · "
AREA = "영역:"


class FormatError(ValueError):
    pass


def area_slots(name):
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
        raise FormatError(f"올바르지 않은 영역 이름 {name!r}")
    path = AREAS / f"{name}.json"
    if not path.is_file():
        raise FormatError(f"등록되지 않은 영역 {name!r}")
    return json.loads(path.read_text(encoding="utf-8"))["required"]


def make_template(title, area):
    if not title.strip() or title.splitlines() != [title]:
        raise FormatError("제목은 비어 있지 않은 한 줄이어야 합니다")
    names = [slot["name"] for slot in area_slots(area)]
    return "\n".join([
        TITLE + title.strip(), f"{AREA} {area}",
        "## 목표", "- 값:", "  출처:", "## 칸",
        *(line for name in names for line in (f"### {name}", "- 값:", "  출처:")),
        "## 하지 말 것", "-", "## 성공 기준", "-",
        "## 열린 질문", EMPTY, "## 부딪힘", EMPTY,
        "## 의도 확인", "- 답:", "  출처:",
        "## 스펙", *(f"- {key}:" for key in SPEC),
        "## 스펙 확인", *(f"- {key}:" for key in SPEC),
        "## 다른 계열 리뷰", "- 리뷰:", "## 작업 시작", "- 답:", "  출처:", "  스펙:", "",
    ])


def split_blocks(lines, prefix, names, section):
    blocks = {}
    current = None
    for line in lines:
        if line.startswith(prefix):
            current = line.removeprefix(prefix).strip()
            if current not in names or current in blocks:
                raise FormatError(f"{section}의 알 수 없거나 중복된 제목 {current!r}")
            blocks[current] = []
        elif current is None:
            raise FormatError(f"{section}의 제목 앞에 내용이 있습니다")
        else:
            blocks[current].append(line)
    return blocks


def read_fields(lines, keys, section):
    result = dict.fromkeys(keys, "")
    seen = set()
    for line in lines:
        key, colon, value = line.removeprefix("- ").partition(":")
        if not colon or key not in result or key in seen:
            raise FormatError(f"{section}의 알 수 없거나 중복된 항목 {key!r}")
        seen.add(key)
        result[key] = value.strip()
    return result


def read_list(lines, section):
    if lines == [EMPTY] and section in ("열린 질문", "부딪힘"):
        return []
    items = []
    for line in lines:
        if line in ("-", "- 없음"):
            continue
        if not line.startswith("- ") or line[2:].strip() == EMPTY:
            raise FormatError(f"{section}에는 '- 항목'을 한 줄씩 적으세요")
        items.append(line[2:].strip())
    return items


def read_document(path):
    # splitlines()는 U+2028 같은 글자에서도 나눠 사용자 원문을 깨뜨린다. 줄바꿈으로만 나눈다.
    lines = [line.strip() for line in path.read_text(encoding="utf-8").split("\n") if line.strip()]
    if not lines or not lines[0].startswith(TITLE):
        raise FormatError("첫 줄에 '# 의도 · <제목>'을 적으세요")
    area = "general"
    if len(lines) > 1 and lines[1].startswith(AREA):
        area = lines.pop(1).removeprefix(AREA).strip() or area
    slots = area_slots(area)
    sections = split_blocks(lines[1:], "## ", SECTIONS, "문서")
    names = [slot["name"] for slot in slots]
    blocks = split_blocks(sections.get("칸", []), "### ", names, "칸")
    fields = {"목표": VALUE, "의도 확인": ANSWER, "스펙": SPEC, "스펙 확인": SPEC,
              "다른 계열 리뷰": ("리뷰",), "작업 시작": START}
    document = {key: read_fields(sections.get(key, []), keys, key) for key, keys in fields.items()}
    document["칸"] = {name: read_fields(blocks.get(name, []), VALUE, name) for name in names}
    for key in ("하지 말 것", "성공 기준", "열린 질문", "부딪힘"):
        lines = sections.get(key, [])
        document[key] = read_list(lines, key)
        if key in ("열린 질문", "부딪힘"):
            document[f"{key} 닫힘"] = lines == [EMPTY]
    return document, slots


def visible(char):
    return (char != '"' and not char.isspace() and char not in FILLERS
            and unicodedata.category(char)[0] not in ("C", "Z") and unicodedata.category(char) not in ("Mn", "Me"))


def from_user(source):
    match = re.fullmatch(r'사용자 "(.+)"', source)
    # 따옴표·공백·보이지 않는 글자만 든 인용은 원문이 아니다.
    return bool(match and any(visible(char) for char in match[1]))


def core(source):
    """인용을 비교할 알맹이: NFKC로 바꾸고 보이지 않는 글자와 문장부호를 뺀다."""
    return "".join(char for char in unicodedata.normalize("NFKC", source)
                   if visible(char) and not unicodedata.category(char).startswith("P"))


def reused(start, intent):
    # "응"·"예"처럼 짧은 답은 두 질문에 똑같이 올 수 있다. 4글자 넘는 같은 원문만 다시 쓴 것으로 본다.
    quotes = [re.fullmatch(r'사용자 "(.+)"', source) for source in (start, intent)]
    if not all(quotes):
        return False
    start_core, intent_core = (core(match[1]) for match in quotes)
    return start_core == intent_core and len(start_core) > 4


def missing_value(fields):
    missing = []
    if fields["값"] in PLACEHOLDERS or not fields["값"]:
        missing.append("값")
    source = fields["출처"]
    if source != "추천 → 예" and not from_user(source):
        missing.append("출처")
    return missing


def confirmed(fields):
    return fields["답"] == "예" and from_user(fields["출처"])


def fingerprint(document):
    """리뷰가 본 의도·스펙. 리뷰 뒤 이 내용이 바뀌면 지문이 달라져 리뷰를 다시 받게 한다."""
    reviewed_text = {
        "목표": document["목표"]["값"], "칸": {name: fields["값"] for name, fields in document["칸"].items()},
        "하지 말 것": document["하지 말 것"], "성공 기준": document["성공 기준"], "스펙": document["스펙"],
    }
    data = json.dumps(reviewed_text, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(data).hexdigest()[:8]


def verdict(document):
    return f"스펙 {fingerprint(document)} · 막음 0"


def reviewed(document, intent):
    """'- 리뷰: <리뷰 파일> · 스펙 <지문> · 막음 0'. 리뷰 파일은 intent.md 옆의 다른 파일이고,
    리뷰가 그 지문을 보고 적은 판정 줄 '스펙 <지문> · 막음 0'이 파일 안에 있어야 한다.
    그래서 스펙이 바뀐 뒤 예전 리뷰 파일에 새 지문만 붙이면 통과하지 않는다."""
    parts = document["다른 계열 리뷰"]["리뷰"].rsplit(" · ", 2)
    name = parts[0]
    if len(parts) != 3 or " · ".join(parts[1:]) != verdict(document) or not name.strip():
        return False
    folder = intent.resolve().parent
    review = (folder / name.strip()).resolve()
    if review.parent != folder or review == intent.resolve() or not review.is_file():
        return False
    try:
        text = review.read_text(encoding="utf-8")
    except UnicodeError:
        return False
    # 리뷰어의 최종 판정은 파일의 마지막 판정이다. '판정:'·글머리표·굵게 같은 꾸밈과 공백은 상관없다.
    # 마지막 판정 뒤에 '막음'이 다시 나오면 다른 꼴의 판정이 뒤에 있는 것이라 막는다(예: 로그의 '판정: 막음 1').
    # 같은 줄에서 판정 바로 뒤에 숫자가 오거나 줄에 화살표가 있으면 바뀐 판정(예: '막음 0 → 1')이라 막는다.
    text = unicodedata.normalize("NFKC", text)
    found = list(VERDICT.finditer(text))
    if not found or found[-1].groups() != (fingerprint(document), "0"):
        return False
    after = text[found[-1].end():]
    line = after.split("\n")[0]
    # 판정 뒤에 '막음'·'판정'·'보류'가 다시 나오면 다른 꼴의 판정이나 지적이 뒤에 있는 것이라 막는다(판정 줄은 파일 끝에 둔다).
    # 같은 줄에는 꾸밈과 괄호, ' · 참고 3' 같은 덧붙임만 올 수 있다. '막음 0 아님'이나 '막음 0 → 1'은 막는다.
    return not re.search("막음|판정|보류|취소|철회", after) and re.fullmatch(r"[\s`*_.]*(\([^()]*\)|·[^→>]*)?[\s`*_.]*", line) is not None


def missing_intent(document, missing_slots):
    missing = []
    for name, fields in [("목표", missing_value(document["목표"])), *missing_slots.items()]:
        if fields:
            missing.append(f"{name} {'·'.join(fields)}")
    missing.extend(name for name in ("하지 말 것", "성공 기준") if not document[name])
    for name in ("열린 질문", "부딪힘"):
        if not document[f"{name} 닫힘"]:
            items = document[name]
            if items:
                missing.extend(f"{name}: {item}" for item in items)
            else:
                missing.append(f"{name}: {EMPTY} 확인")
    if not confirmed(document["의도 확인"]):
        missing.append("의도 확인 (답 예와 사용자 인용 출처)")
    return missing


def missing_spec(document):
    missing = [f"스펙 {key} 값" for key in SPEC if document["스펙"][key] in PLACEHOLDERS or not document["스펙"][key]]
    missing.extend(f"스펙 확인 {key} (답 예)" for key in SPEC if document["스펙 확인"][key] != "예")
    return missing


def check(document, stage, missing_slots, intent):
    missing = missing_intent(document, missing_slots)
    if missing or stage == "intent":
        return missing
    missing = missing_spec(document)
    if missing or stage == "spec":
        return missing
    if not reviewed(document, intent):
        missing.append("다른 계열 리뷰 (리뷰 파일 끝의 판정 줄과 스펙 지문·막음 0)")
    missing.extend(missing_start(document))
    return missing


def missing_start(document):
    start = document["작업 시작"]
    if not confirmed(start):
        return ["작업 시작 (답 예와 사용자 인용 출처)"]
    if reused(start["출처"], document["의도 확인"]["출처"]):
        # 의도 확인의 답을 시작 답으로 다시 쓰면 ④가 빠진다.
        return ["작업 시작 (의도 확인과 다른 사용자 답)"]
    if start["스펙"] != fingerprint(document):
        # 스펙이 바뀌면 예전 스펙에 받은 시작 답은 쓰지 않는다.
        return [f"작업 시작 (지금 스펙 {fingerprint(document)}에 받은 답: 예전 답·출처·스펙을 지우고 다시 묻기)"]
    return []


def show_next(document, slots, missing_slots, intent):
    # 추천을 먼저 보인다. 기록이 없을 때 쓸 기본값을 질문 옆에 함께 낸다.
    questions = [f"{slot['name']}: {slot['questions'][0]}"
                 + (f" · 추천(기본값): {slot['default_recommendation']}" if slot.get("default_recommendation") else "")
                 for slot in slots if missing_slots[slot["name"]]]
    blanks = len(questions) + len(document["열린 질문"]) + bool(missing_value(document["목표"]))
    questions.extend(f"열린 질문: {item}" for item in document["열린 질문"])
    questions.extend(f"부딪힘: {item}" for item in document["부딪힘"])
    if missing_value(document["목표"]):
        questions.append("목표 한 줄: 작업의 목표를 한 문장으로 어떻게 적을까요?")
    for key in ("하지 말 것", "성공 기준"):
        if not document[key]:
            questions.append(f"{key}: 어떤 항목을 적을까요?")
    for key in ("열린 질문", "부딪힘"):
        if not document[f"{key} 닫힘"] and not document[key]:
            questions.append(f"{key}: 남은 항목이 있나요?")

    if not questions:
        if not confirmed(document["의도 확인"]):
            questions.append("의도 확인: 정리한 의도가 맞나요?")
        else:
            questions = missing_spec(document)
            if not questions and not reviewed(document, intent):
                questions.append(f"다른 계열 리뷰: 지문 {fingerprint(document)}을 넘겨 리뷰를 받고, 리뷰 파일 끝에 "
                                 f"'스펙 {fingerprint(document)} · 막음 N' 판정 줄을 남기게 하기. 막음 0이면 "
                                 f"'- 리뷰: <리뷰 파일> · {verdict(document)}'로 적기")
            elif not questions and missing_start(document):
                questions.append(f"작업 시작: 이 스펙대로 시작할까요? · 예전 시작 답은 지우고 새로 받은 답과 함께 '스펙: {fingerprint(document)}' 적기"
                                 + (" · 의도 확인과 다른 답으로 받기" if confirmed(document["작업 시작"]) and reused(
                                     document["작업 시작"]["출처"], document["의도 확인"]["출처"]) else ""))

    for question in questions[:4]:
        print(f"- {question}")
    print(f"빈칸: {blanks}")
    if blanks > 5:
        print("보드 제안")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    new = commands.add_parser("new", help="의도 파일 틀 만들기")
    new.add_argument("file", type=Path)
    new.add_argument("--area", default="general")
    new.add_argument("--title", required=True)
    verify = commands.add_parser("check", help="단계별 확정 여부 검사")
    verify.add_argument("file", type=Path)
    verify.add_argument("--stage", choices=STAGES, default="start")
    next_questions = commands.add_parser("next", help="다음에 물을 항목 보기")
    next_questions.add_argument("file", type=Path)
    args = parser.parse_args()

    try:
        if args.command == "new":
            template = make_template(args.title, args.area)
            try:
                with args.file.open("x", encoding="utf-8") as stream:
                    stream.write(template)
            except FileExistsError:
                print("이미 파일이 있습니다", file=sys.stderr)
                return 1
            return 0

        document, slots = read_document(args.file)
        missing_slots = {name: missing_value(fields) for name, fields in document["칸"].items()}
        if args.command == "next":
            show_next(document, slots, missing_slots, args.file)
            return 0
        missing = check(document, args.stage, missing_slots, args.file)
        for item in missing:
            print(item)
        return int(bool(missing))
    except (FormatError, OSError, UnicodeError, json.JSONDecodeError) as error:
        print(f"형식 오류: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
