import json
from pathlib import Path

E = Path("C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/r4/E11-c")
log = (E / "mutants-legA.log").read_text(encoding="utf-8", errors="replace")
line = next(item for item in log.splitlines() if item.startswith("MUTATION-RESULTS "))
results = json.loads(line[len("MUTATION-RESULTS ") :])
catalogue = {
    "title": "E11 adopted mutation catalogue (replacement for the lost test-strategy rows)",
    "status": (
        "ADOPTED REPLACEMENT by Claude 85437152 (E11-c). The original M5 row texts stay "
        "UNRECOVERED except M5-07/M5-08 (PLAN E4 line); the NEW definitions are not recovered "
        "originals, aliases or prior kills."
    ),
    "source_commit_mutated": "1ba015341 sources; oracles of 28de63cdf before ruff format",
    "runner": (
        "linux_gate.py pytest --leg A --label E11-c-mut-A -- mutc/test_mut_e11c.py -s "
        "(x86_64, Py 3.14.8); driver review/mut_driver.py.txt"
    ),
    "credit_rule": (
        "KILLED only on exit 1 with FAILED lines whose message is an assertion and no ERROR; "
        "control GREEN before (19 passed) and after (19 passed); byte-exact restore asserted"
    ),
    "M5-07": (
        "ORIGINAL definition (UNIQUE dispatch key dropped, PLAN E4); not re-run here: its "
        "mutated SQL and witness are unchanged. E4 evidence p5-r1/e45-mutants/results.json M01 "
        "KILLED by tests/unit/store/test_e4_journal.py::"
        "test_native_dispatch_key_constraint_is_independent_and_rolls_back_sql_duplicate"
    ),
    "M5-08": "ORIGINAL definition 'CAS replaced by a blind update', on the E11 TX2 claim CAS",
    "M5-68/69/79": "E11-b review mutants M05/M06/M09 adopted under these ids, re-run here",
    "rows": results,
}
(E / "mutation-catalogue.json").write_text(json.dumps(catalogue, indent=1), encoding="utf-8")
print(len(results), sum(row["verdict"] == "KILLED" for row in results))
