"""Summarize PROBE_JSON lines of a probe log: per sample, every audit_log statement and body."""

import json
import sys
from collections import Counter

path = sys.argv[1]
detail = len(sys.argv) > 2
with open(path, encoding="utf-8", errors="replace") as handle:
    records = [
        json.loads(line.split("PROBE_JSON ", 1)[1])
        for line in handle
        if "PROBE_JSON " in line
    ]
for rec in records:
    new = rec["new_audit_seq"]
    print(
        f"== mode={rec['mode']} target={rec['target']} revision={rec['revision']} "
        f"audit_rows_before={rec['audit_rows_total_before']} after={rec['audit_rows_total_after']} "
        f"new_seq={new} checkpoints={rec['checkpoints']}"
    )
    print("   pre:", rec["pre"])
    print("   commit_work:", rec["commit_work"])
    print(
        "   bodies:",
        [(b["caller"], b["seq"] - new, b["action"]) for b in rec["bodies"]],
    )
    shapes = Counter()
    for st in rec["audit_statements"]:
        params = st["params"]
        rel = [p - new if isinstance(p, int) and abs(p - new) < 5 and p > 3 else p for p in params] if isinstance(params, list) else params
        origin = st["origin"][0] if st["origin"] else "?"
        key = (st["conn"], st["sql"][:90], str(rel), st.get("rows"), str([s - new for s in st.get("seqs", [])]), origin)
        shapes[key] += 1
    for key, count in shapes.items():
        print("   SQL", count, "x", key)
    if detail:
        for st in rec["audit_statements"]:
            print("      ORIGIN", st["sql"][:60], "|", " <- ".join(st["origin"]))
    native = Counter(n["sql"][:100] for n in rec["native_trace_audit"])
    print("   native trace audit_log statements:", sum(native.values()))
    for sql, count in native.items():
        print("     NATIVE", count, "x", sql)
    print(
        "   all writer stmts:", rec["writer_statements_all"],
        "reader stmts:", rec["reader_statements_all"],
        "readers opened:", rec["readers_opened"],
    )
    print("   prefix before:", rec["prefix_before"])
    print("   prefix after: ", rec["prefix_after"])
