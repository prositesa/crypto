"""Prepare static-only validation scripts for the exact e367 cache projection."""

from pathlib import Path

OUT = Path(__file__).parent
SIBLING = OUT.parent / "lock-parent-contract-cc65" / "measured-parent-only"
for name in ("static_check.py", "check_typing.py"):
    text = (SIBLING / name).read_text(encoding="utf-8")
    text = text.replace("cc65b761f283a0f2f3a05a7db52199abe2ef1ab7", "e36773bbba3a79642f21e4544bee3b059f586bd0")
    (OUT / name).write_text(text, encoding="utf-8")
