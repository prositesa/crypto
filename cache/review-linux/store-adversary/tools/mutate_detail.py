"""Every failing test of chosen mutants (no -x).
Usage: python -I mutate_detail.py TESTS=ID,ID [TESTS=ID ...]   (TESTS comma separated too)"""

import json
import sys

sys.path.insert(0, "/review")
import mutate  # noqa: E402

BY_ID = {m[0]: m for m in mutate.M}
for group in sys.argv[1:]:
    tests_text, _, ids_text = group.partition("=")
    tests = tests_text.split(",")
    for ident in ids_text.split(","):
        _ident, rel, edits, _first, what = BY_ID[ident]
        path = mutate.WORK / rel
        original = path.read_text(encoding="utf-8")
        mutated = mutate.apply(edits, original)
        if mutated is None:
            print("DETAIL", ident, "SETUP-MISMATCH", flush=True)
            continue
        path.write_text(mutated, encoding="utf-8")
        try:
            code, failed, last = mutate.pytest(tests, f"detail-{ident}", "B", stop=False)
        finally:
            path.write_text(original, encoding="utf-8")
        print("DETAIL", ident, json.dumps({"what": what, "tests": tests, "exit": code,
                                            "failed": failed, "last": last}), flush=True)
