"""Prepare immutable v2 after two measured static-only v1 diagnostics."""
from pathlib import Path

area = Path(__file__).resolve().parent
output = area / "v2"
output.mkdir(exist_ok=False)
script = (area / "prepare_candidate.py").read_text(encoding="utf-8")
script = script.replace("O = Path(__file__).resolve().parent", "O = Path(__file__).resolve().parent")
script = script.replace(
    "new_doc = ('    \"\"\"Schema metadata does not replay order data; the real order verifier withdraws '\n           'this lifetime.\"\"\"')",
    "new_doc = '    \"\"\"Schema metadata stays readable; the actual order read detects financial corruption.\"\"\"'",
)
script = script.replace(
    "            assert not lifetime._integrity_failed\n            assert not lifetime._withdrawn\n            assert not halted.is_set()",
    "            assert (lifetime._integrity_failed, lifetime._withdrawn, halted.is_set()) == (\n                False,\n                False,\n                False,\n            )",
)
(output / "prepare_candidate.py").write_text(script, encoding="utf-8", newline="\n")
(output / "check_static.py").write_bytes((area / "check_static.py").read_bytes())
