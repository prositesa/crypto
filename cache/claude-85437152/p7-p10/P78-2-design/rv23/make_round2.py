"""Round 2: M03 with a unique anchor, and the two survivors against the reviewer killer tests."""

import json
import sys

K = ["-k", "not owned_s09 and not controlled_non_events and not documented"]
L0 = [
    "tests/unit/brain/test_cli_parsers.py",
    "tests/unit/brain/test_specs.py",
    "tests/unit/brain/test_fixture_conformance.py",
    "tests/unit/brain/test_catalog.py",
    "tests/unit/brain/test_outputs.py",
    *K,
]
KILL = ["tests/unit/brain/test_rv23_killers.py"]
CLI = "src/trader_domain/brain_cli.py"
CP = "src/trader_harness/providers/claude/prep.py"
M = [
    {"id": "T6-M03", "file": CLI,
     "old": "    if not seen:\n        reading.refuse(ParseFault.EMPTY, None)\n    elif reading.finals == 0:\n"
            "        reading.refuse(ParseFault.NO_FINAL, None)\n    return reading.frozen()\n\n\n# --- agy JSON envelope",
     "new": "    if not seen:\n        reading.finals = 1\n        reading.final_ok = True\n        reading.init_seen = True\n"
            "        reading.structured_output_json = '{\"decision\":\"HOLD\"}'\n    elif reading.finals == 0:\n"
            "        reading.refuse(ParseFault.NO_FINAL, None)\n    return reading.frozen()\n\n\n# --- agy JSON envelope",
     "tests": L0, "desc": "M03 empty claude output becomes a HOLD answer"},
    {"id": "R06-token-classes-vs-killer", "file": CLI,
     "old": "_DIGIT.search(run) and _LOWER.search(run) and _UPPER.search(run)",
     "new": "_LOWER.search(run) and _UPPER.search(run)", "tests": KILL,
     "desc": "survivor R06 against the reviewer killer test"},
    {"id": "R09-anc-special-vs-killer", "file": CP,
     "old": "view.mode & (ANCESTOR_WRITABLE | SPECIAL_MODE_BITS)", "new": "view.mode & ANCESTOR_WRITABLE",
     "tests": KILL, "desc": "survivor R09 against the reviewer killer test"},
]
json.dump(M, open(sys.argv[1], "w", encoding="utf-8"), indent=1)
print(len(M))
