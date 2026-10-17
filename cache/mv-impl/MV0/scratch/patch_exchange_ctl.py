"""Scratch patch: ``exchange status --symbols`` accepts the CJK-named perpetuals (plan ADDENDUM).

Escapes are built from chr(92): the editing tool would turn a typed backslash-u into the character.
"""

from pathlib import Path

B = chr(92)
PATH = Path("src/trader/admin/ctl/exchange.py")
text = PATH.read_text(encoding="utf-8")
old = '_SYMBOL_PATTERN: Final = r"[A-Z0-9_]{2,40}"\n'
new = (
    "# Upper case ASCII letters, digits, underscore and the CJK ideographs U+3400-U+4DBF and\n"
    "# U+4E00-U+9FFF: Binance lists USD-M perpetuals named in Chinese (BX-ENV-07; the multi-venue\n"
    "# plan's ADDENDUM on non-ASCII symbols, task MV0: accepted, never silently refused).\n"
    f'_SYMBOL_PATTERN: Final = r"[A-Z0-9_{B}u3400-{B}u4DBF{B}u4E00-{B}u9FFF]{{2,40}}"\n'
)
assert text.count(old) == 1
PATH.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
print("patched")
