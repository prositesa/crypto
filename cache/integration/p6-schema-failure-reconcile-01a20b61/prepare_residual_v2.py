"""Retain the measured v1 format finding and prepare only its exact formatting repair."""
from pathlib import Path

O = Path(__file__).resolve().parent
text = (O / "prepare_residual_candidates.py").read_text(encoding="utf-8")
text = text.replace(' / "residual-v1"', ' / "residual-v2"', 1)
old = 'pending_new = "            await asyncio.wait_for(\\n                observed.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000\\n            )"'
new = 'pending_new = "            await asyncio.wait_for(observed.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)"'
assert text.count(old) == 1
text = text.replace(old, new, 1)
(O / "prepare_residual_candidates_v2.py").write_text(text, encoding="utf-8", newline="\n")
check = (O / "check_residual_candidates.py").read_text(encoding="utf-8")
check = check.replace(' / "residual-v1"', ' / "residual-v2"', 1)
(O / "check_residual_candidates_v2.py").write_text(check, encoding="utf-8", newline="\n")
