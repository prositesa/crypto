"""Apply the CACHE R2 receipt delta to byte-verified frozen d833 Gate source only."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAMES = json.loads((ROOT / "poison-names.json").read_text(encoding="utf-8"))
name = "scripts/linux_gate.py"
text = (ROOT / "before" / name).read_text(encoding="utf-8")


def one(old: str, new: str) -> None:
    global text
    assert text.count(old) == 1, (old[:100], text.count(old))
    text = text.replace(old, new)


constants = (
    "\n_BRAIN_COMPOSED_POISON_NAMES: Final = (\n"
    + "".join(f"    {value!r},\n" for value in NAMES)
    + ")\n_BRAIN_COMPOSED_LEAK_SURFACES: Final = (\n"
    + '    "argv", "env", "stdin", "cwd", "logs", "results",\n)\n'
    + "_BRAIN_COMPOSED_SURFACE_CAP: Final = 4 * 1024 * 1024\n"
    + "_BRAIN_COMPOSED_PROC_ATTEMPT_COUNT: Final = 2\n"
    + "_BRAIN_COMPOSED_SECURITY_WORKER_COUNT: Final = 1\n"
    + "_BRAIN_COMPOSED_SURFACE_READ_CAP: Final = 16\n"
)
one("\nRELEASE_MIN_EPOCH: Final =", constants + "\nRELEASE_MIN_EPOCH: Final =")
one(
    '        "tests/unit/deploy/test_brain_spawn_helper.py",\n',
    '        "tests/unit/deploy/test_brain_spawn_helper.py",\n'
    '        "tests/unit/deploy/brain_security_controls.py",\n',
)
one("\ndef brain_composed_native_findings(", (ROOT / "security_helpers.py.txt").read_text(encoding="utf-8") + "\ndef brain_composed_native_findings(")
one(
    'set(case) != {"scenario", "runner", "observation", "workers"}',
    'set(case) != {"scenario", "runner", "observation", "workers", "security"}',
)
one(
    '            workers.add((child["pid"], child["start_ticks"]))\n    if (',
    '            workers.add((child["pid"], child["start_ticks"]))\n'
    '        if _brain_composed_security_refused(case, report["root_pid"]):\n'
    '            return failure\n'
    '        attacker = case["security"]["proc_probe"]["attacker"]\n'
    '        workers.add((attacker["pid"], attacker["start_ticks"]))\n'
    '    if (',
)
one(
    'len(workers) != _BRAIN_COMPOSED_CASE_COUNT * _BRAIN_COMPOSED_WORKER_COUNT',
    'len(workers)\n'
    '        != _BRAIN_COMPOSED_CASE_COUNT\n'
    '        * (_BRAIN_COMPOSED_WORKER_COUNT + _BRAIN_COMPOSED_SECURITY_WORKER_COUNT)',
)
(ROOT / "source" / name).write_text(text, encoding="utf-8", newline="\n")
