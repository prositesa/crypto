"""Repair line 275 of tests/unit/brain/test_brain_context.py: its two non-ASCII suffixes are
UTF-8 text read as cp1256 (U+00E9 and the Arabic word of line 71). Undo the round trip and write
them as escapes, the way line 71 writes the same Arabic word. Run from the worktree root.
"""

PATH = "tests/unit/brain/test_brain_context.py"
BS = chr(92)

with open(PATH, encoding="utf-8", newline="") as handle:
    lines = handle.read().split("\n")
line = lines[274]
assert line.startswith('@pytest.mark.parametrize("suffix", ['), line
repaired = line
for word in ("é", "العربية"):
    damaged = word.encode("utf-8").decode("cp1256")
    assert repaired.count(f'"{damaged}"') == 1, ascii(word)
    escaped = "".join(f"{BS}u{ord(ch):04x}" for ch in word)
    repaired = repaired.replace(f'"{damaged}"', f'"{escaped}"')
assert all(ord(ch) < 128 for ch in repaired)
lines[274] = repaired
print(repaired)
with open(PATH, "w", encoding="utf-8", newline="") as handle:
    handle.write("\n".join(lines))
