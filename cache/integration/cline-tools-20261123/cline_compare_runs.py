"""Compare failed test ids of linux_gate summary.json files (log parsing only, no product code).

usage: python -I cline_compare_runs.py <new summary.json> <old summary.json> [<old2> ...] [--scope PATHS_FILE]
Prints counts, ids failing only in NEW (regressions vs every old run), ids fixed vs the first old run.
With --scope, old ids are limited to tests under the given paths (so a narrower new run is fair).
"""

import json
import sys
from pathlib import Path


def failed(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    step = next(v for k, v in data["steps"].items() if k.startswith("pytest"))
    report = step["report"]
    return {f["id"] for f in report["failures"]}, report.get("outcomes", {})


def in_scope(test_id, scope):
    file = test_id.split("::")[0]
    return any(file == p or file.startswith(p.rstrip("/") + "/") for p in scope)


def main():
    args = sys.argv[1:]
    scope = None
    if "--scope" in args:
        i = args.index("--scope")
        scope = [l.strip() for l in Path(args[i + 1]).read_text(encoding="utf-8-sig").splitlines() if l.strip()]
        args = args[:i] + args[i + 2 :]
    new_ids, new_out = failed(args[0])
    olds = [failed(p) for p in args[1:]]
    print("NEW", args[0].split("/")[-4] if "/" in args[0] else args[0], new_out, "failed ids:", len(new_ids))
    union_old = set()
    for path, (ids, out) in zip(args[1:], olds):
        if scope:
            ids = {i for i in ids if in_scope(i, scope)}
        union_old |= ids
        print("OLD", path.replace("\\", "/").split("/")[-4], out, "failed ids in scope:", len(ids))
    regressions = sorted(new_ids - union_old)
    first = olds[0][0] if olds else set()
    if scope:
        first = {i for i in first if in_scope(i, scope)}
    fixed = sorted(first - new_ids)
    print(f"\nONLY IN NEW (not failing in any old run): {len(regressions)}")
    for r in regressions:
        print("  !", r)
    print(f"\nFIXED vs first old (failing there, passing now or not run): {len(fixed)}")
    for r in fixed[:60]:
        print("  +", r)


main()
