"""Markdown integrity of docs/ (throwaway, .cache): table rows, code fences, line endings."""

import pathlib
import re

SPLIT = re.compile(r"(?<!\\)\|")
bad = 0
fence = 0
crlf = 0
tables = 0
files = 0
for p in sorted(pathlib.Path("C:/Users/NSDAA/CRYPTO/docs").rglob("*.md")):
    files += 1
    raw = p.read_bytes()
    if b"\r\n" in raw:
        crlf += 1
    text = raw.decode("utf-8")
    if text.count("```") % 2:
        fence += 1
        print("odd number of code fences:", p)
    lines = text.split("\n")
    i = 0
    in_fence = False
    while i < len(lines):
        if lines[i].startswith("```"):
            in_fence = not in_fence
        if not in_fence and lines[i].startswith("|"):
            j = i
            while j < len(lines) and lines[j].startswith("|"):
                j += 1
            block = lines[i:j]
            tables += 1
            width = len(SPLIT.split(block[0].strip())) - 2
            for k, line in enumerate(block):
                if len(SPLIT.split(line.strip())) - 2 != width:
                    bad += 1
                    if bad <= 8:
                        print("row with a different cell count:", p.name, i + k + 1)
            i = j
        else:
            i += 1
print(f"files={files} tables={tables} rows_with_wrong_cell_count={bad} files_with_odd_fences={fence} files_with_CRLF={crlf}")
