#!/usr/bin/env python3
"""Print Korean phrasing candidates from a UTF-8 draft without editing it."""

import argparse
import re
import sys
from pathlib import Path


RULES = (
    ("about", re.compile(r"에[ \t]+대(?:해서?|하여|한)(?![가-힣])")),
    ("via", re.compile(r"[을를][ \t]+통해(?:서)?(?![가-힣])")),
    ("regarding", re.compile(r"(?:과|와)[ \t]+관련(?:하여|해서|된)(?![가-힣])")),
    ("based-on", re.compile(r"에[ \t]+기반(?:하여|해서|한)(?![가-힣])")),
    ("by-agent", re.compile(r"에[ \t]+의해(?:서)?(?![가-힣])")),
    ("double-passive", re.compile(r"되어[지진질져졌집짐][가-힣]*")),
    ("stock-praise", re.compile(r"(?<![가-힣])(?:전례[ \t]+없는(?![가-힣])|획기적인[ \t]+혁신)")),
    ("stock-ending", re.compile(r"(?<![가-힣])(?:귀추가[ \t]+주목|새로운[ \t]+지평을[ \t]+열)")),
)

FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
PROTECTED = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)|https?://[^\s<>()\[\]]+")


def findings(draft):
    fence = ""
    for number, line in enumerate(draft.splitlines(), 1):
        marker = FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = ""
            continue
        if marker and (marker[1][0] == "~" or "`" not in marker[2]):
            fence = marker[1]
            continue

        # Check prose spans separately so a match cannot cross code or a URL.
        start = 0
        hits = []
        for protected in PROTECTED.finditer(line):
            hits.extend(line_hits(line, start, protected.start()))
            start = protected.end()
        hits.extend(line_hits(line, start, len(line)))
        for column, rule, phrase in sorted(hits):
            yield number, column, rule, phrase


def line_hits(line, start, end):
    for rule, pattern in RULES:
        for match in pattern.finditer(line, start, end):
            yield match.start() + 1, rule, match.group()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draft", nargs="?", default="-", help="UTF-8 file or - for standard input")
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read() if args.draft == "-" else Path(args.draft).read_bytes()
        draft = raw.decode("utf-8-sig")
    except (OSError, UnicodeError) as error:
        parser.exit(2, f"check.py: {error}\n")

    found = False
    for line, column, rule, phrase in findings(draft):
        print(f"{line}:{column}: {rule}: {phrase}")
        found = True
    return int(found)


if __name__ == "__main__":
    sys.exit(main())
