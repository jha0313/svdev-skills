"""Lossless prompt transport: JSON metadata and verbatim, length-framed text files.

Only the model input representation changes. Persisted records, citable paths,
numbered evidence lines and all text (including whitespace) remain untouched.
"""

import json
import re
import sys
from pathlib import Path


def compact_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def text_record(label, data, files):
    """Frame by Unicode character count, so even delimiter-looking data is literal."""
    parts = [f"{label} {compact_json({'data': data, 'file_count': len(files)})}\n"]
    for path, text in files.items():
        parts.extend(
            [
                f"FILE {compact_json({'path': path, 'chars': len(text)})}\n",
                text,
                "\n",
            ]
        )
    return "".join(parts)


def source_data(analysis):
    return text_record(
        "SOURCE",
        {key: value for key, value in analysis.items() if key != "contents"},
        analysis["contents"],
    )


def judge_data(packet):
    return "".join(text_record("CASE", p["case"], p["evidence"]) for p in packet)


def source_prompt_data(analysis):
    literal = (
        "SOURCE의 data는 분석 metadata이며 FILE은 경로와 chars(Unicode 글자 수) 뒤의 원문입니다. 모든 파일을 읽으세요.\n"
        + source_data(analysis)
    )
    # Framing overhead can exceed escaping savings for a very small skill.
    return min((compact_json(analysis), literal), key=len)


def judge_prompt_data(packet):
    literal = (
        "CASE의 data는 사례 전체이며 FILE은 path와 chars(Unicode 글자 수) 뒤의 줄 번호가 붙은 원문입니다. 모든 파일을 읽고 원래 path·줄 번호로 인용하세요.\n"
        + judge_data(packet)
    )
    return min((compact_json(packet), literal), key=len)


def change_plan(analysis, patch):
    """패치를 적용하지 않고 변경 전 소스와 대조할 진입점·입력 경계를 찾아요."""
    sources = analysis["contents"]
    prefix = analysis["name"] + "/"
    sections = re.split(
        r"(?m)^--- (?:a/)?([^\t\n]+)(?:\t[^\n]*)?\n\+\+\+ (?:b/)?([^\t\n]+)(?:\t[^\n]*)?\n",
        patch,
    )
    targets = {}
    changes = []

    def add(kind, path, entry, detail):
        targets.setdefault(kind, dict(kind=kind, path=path, entry=entry, detail=detail))

    for old, new, body in zip(sections[1::3], sections[2::3], sections[3::3]):
        path = new.removeprefix(prefix)
        if new == "/dev/null":
            # 변경하지 않은 소비자도 삭제한 설치 자원에 의존할 수 있어요.
            for file, text in sources.items():
                if not file.endswith(".py") or old not in text:
                    continue
                for lineno, line in enumerate(text.splitlines(), 1):
                    if f'"{old}"' in line or f"'{old}'" in line:
                        definitions = re.findall(
                            r"(?m)^\s*def (\w+)\(",
                            "\n".join(text.splitlines()[:lineno]),
                        )
                        add(
                            "installed",
                            file,
                            definitions[-1] if definitions else file,
                            old,
                        )
            continue
        if not (
            new.startswith(prefix)
            or path in sources
            or any(key.startswith(str(Path(path).parent) + "/") for key in sources)
        ):
            continue
        if (
            path.endswith(".py")
            and old == "/dev/null"
            and Path(path).stem in sys.stdlib_module_names
        ):
            add("stdlib", path, Path(path).stem, str(Path(path).parent))
        if path not in sources or path.startswith("tests/"):
            continue
        hunks = re.split(r"(?m)^@@ [^@]+ @@([^\n]*)\n", body)
        for header, hunk in zip(hunks[1::2], hunks[2::2]):
            lines = hunk.splitlines()
            changed = [line for line in lines if line.startswith(("+", "-"))]
            if not changed:
                continue
            heading = header
            for line in lines:
                if line.startswith(("+", "-")):
                    break
                if line.startswith(" def "):
                    heading = line
            match = re.search(r"\bdef (\w+)\(", heading)
            entry = match[1] if match else path
            excerpt = "\n".join(changed[:8])[:650]
            if len(changes) < 20:
                changes.append(dict(path=path, entry=entry, edits=excerpt))
            if not path.endswith(".py"):
                continue
            # 한 덩어리 뒤쪽의 새 함수는 기존 호출 계약에 속하지 않아요.
            local = re.split(
                r"(?m)^[+-](?:async )?(?:def|class) ", "\n".join(changed), maxsplit=1
            )[0]
            if match and re.search(
                r"\.(?:iterdir|glob|rglob|listdir|scandir)\(", local
            ):
                add("mixed", path, entry, excerpt)
            imports = re.findall(r"(?m)^\+[ \t]+(?:from|import) (\w+)", local)
            if match and any(m not in sys.stdlib_module_names for m in imports):
                add("external", path, entry, "\n".join(lines[:13])[:850])
    return {"targets": list(targets.values()), "changes": changes}
