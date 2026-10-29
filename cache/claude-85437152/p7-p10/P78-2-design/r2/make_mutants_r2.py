"""P78-2 round 2: mutants for the tests added on claude/p7-p8-docs (R06, R09, gemini uid 0).

Each mutant runs twice: against the NEW test file (must be KILLED) and against the origin
test file copied as test_orig_*.py (documents that the old suite let it survive).
"""

import json
import sys

CLI = "src/trader_domain/brain_cli.py"
CP = "src/trader_harness/providers/claude/prep.py"
GP = "src/trader_harness/providers/gemini/prep.py"
NEW = {
    CLI: ["tests/unit/brain/test_cli_parsers.py"],
    CP: ["tests/unit/brain/test_prep_claude.py"],
    GP: ["tests/unit/brain/test_prep_gemini.py"],
}
OLD = {
    CLI: ["tests/unit/brain/test_orig_cli_parsers.py"],
    CP: ["tests/unit/brain/test_orig_prep_claude.py"],
    GP: ["tests/unit/brain/test_orig_prep_gemini.py"],
}
M = [
    {"id": "R06-digit", "file": CLI, "old": "_DIGIT.search(run) and _LOWER", "new": "_LOWER",
     "desc": "token-shaped run no longer needs a digit"},
    {"id": "R06b-lower", "file": CLI, "old": "_DIGIT.search(run) and _LOWER.search(run) and",
     "new": "_DIGIT.search(run) and", "desc": "token-shaped run no longer needs a lower-case letter"},
    {"id": "R06c-upper", "file": CLI, "old": "and _LOWER.search(run) and _UPPER.search(run)",
     "new": "and _LOWER.search(run)", "desc": "token-shaped run no longer needs an upper-case letter"},
    {"id": "R09-special", "file": CP, "old": "view.mode & (ANCESTOR_WRITABLE | SPECIAL_MODE_BITS)",
     "new": "view.mode & ANCESTOR_WRITABLE", "desc": "claude ancestor setuid/setgid/sticky accepted"},
    {"id": "G0-uid0", "file": GP, "old": "uid <= ROOT_UID", "new": "uid < ROOT_UID",
     "desc": "gemini account uid 0 (root) accepted"},
]
out = []
for m in M:
    out.append(dict(m, id=m["id"] + "-new", tests=NEW[m["file"]]))
    out.append(dict(m, id=m["id"] + "-orig", tests=OLD[m["file"]]))
json.dump(out, open(sys.argv[1], "w", encoding="utf-8"), indent=1)
print(len(out))
