"""Prepare ordinary static shadow checks without product imports or tests."""

from pathlib import Path

OUT = Path(__file__).parent
PRIOR = OUT.parent / "native55-execution/local-evidence-ctime-e367"
for name in ("static_check.py", "check_typing.py"):
    text = (PRIOR / name).read_text(encoding="utf-8")
    text = text.replace("e36773bbba3a79642f21e4544bee3b059f586bd0", "4c2399027f0b965601146b8a547e6bbeddbb40fd")
    (OUT / name).write_text(text, encoding="utf-8")
