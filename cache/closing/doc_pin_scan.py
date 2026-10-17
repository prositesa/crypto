"""List every docs/ line that still names a pre-re-lock version, with whether it carries a label (throwaway, .cache)."""
import pathlib
import re

root = pathlib.Path("C:/Users/NSDAA/CRYPTO/docs")
pat = re.compile(r"(pydantic[^|\n]{0,40}2\.14\.0|2\.14\.0|fastapi[^|\n]{0,30}0\.143|0\.143\.0|2\.1\.4\b|6\.12\.0|pydantic-core[^|\n]{0,20}2\.50|pycparser[^|\n]{0,20}3\.1\b|opentelemetry-api[^|\n]{0,30}1\.45\.1|iniconfig[^|\n]{0,20}2\.3\.1)", re.I)
label = re.compile(r"PIN MOVED|earlier lock|first lock|before the re-lock|superseded|SUPERSEDED|2026-10-08|record of|state of that day|HAND-RUN|old|was |were |then|moved|PROPOSED|NOT RATIFIED|687", re.I)
unlabelled = []
total = 0
for p in sorted(root.rglob("*.md")):
    rel = p.relative_to(root).as_posix()
    lines = p.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines, 1):
        if pat.search(line):
            total += 1
            window = " ".join(lines[max(0, i - 2): i + 1])
            if not label.search(window):
                unlabelled.append((rel, i, line[:200]))
print("lines naming an old version:", total)
print("without any label in a 3-line window:", len(unlabelled))
for u in unlabelled:
    print(u)
