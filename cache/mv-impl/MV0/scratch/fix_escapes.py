"""Scratch patch: write the CJK ranges and the odd test characters as ASCII escapes.

The editing tool turns a backslash-u escape into the character itself, so the escapes are built
here from chr(92) (a backslash) and code points, never typed.
"""

from pathlib import Path

B = chr(92)


def esc(code: int) -> str:
    return f"{B}u{code:04X}"


def lit(code: int) -> str:
    return chr(code)


# venues.py: the pattern with escapes
path = Path("src/trader_domain/venues.py")
text = path.read_text(encoding="utf-8")
old = f'r"^[A-Z0-9{lit(0x3400)}-{lit(0x4DBF)}{lit(0x4E00)}-{lit(0x9FFF)}]{{1,20}}$"'
new = f'r"^[A-Z0-9{esc(0x3400)}-{esc(0x4DBF)}{esc(0x4E00)}-{esc(0x9FFF)}]{{1,20}}$"'
if text.count(old) == 1:  # already done by an earlier run otherwise
    text = text.replace(old, new)
    path.write_text(text, encoding="utf-8", newline="\n")

# test_venues.py: the refused coin keys as escapes
path = Path("tests/unit/domain/test_venues.py")
text = path.read_text(encoding="utf-8")
pairs = [
    (f'"{lit(0xFF22)}{lit(0xFF34)}{lit(0xFF23)}"', f'"{esc(0xFF22)}{esc(0xFF34)}{esc(0xFF23)}"'),
    (f'"{lit(0x0411)}{lit(0x0422)}{lit(0x0426)}"', f'"{esc(0x0411)}{esc(0x0422)}{esc(0x0426)}"'),
    (f'"{lit(0x00C4)}BC"', f'"{esc(0x00C4)}BC"'),
    (f'"{lit(0x3105)}"', f'"{esc(0x3105)}"'),
    (f'"{lit(0x9FB0)}" + "{lit(0x3000)}"', f'"{esc(0x9FB0)}{esc(0x3000)}"'),
    (
        f'"{lit(0x3400)}{lit(0x4DBF)}{lit(0x4E00)}{lit(0x9FFF)}"',
        f'"{esc(0x3400)}{esc(0x4DBF)}{esc(0x4E00)}{esc(0x9FFF)}"',
    ),
    (f'"{lit(0x3400)}"]', f'"{esc(0x3400)}"]'),
]
for old, new in pairs:
    assert text.count(old) == 1, old
    text = text.replace(old, new)
path.write_text(text, encoding="utf-8", newline="\n")
print("patched")
