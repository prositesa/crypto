"""Run the inherited 5b controls and the newly observed fields in the exact candidate scanner."""
from collections import Counter
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
parent_test = (here.parent / "test_candidate.py").read_text(encoding="utf-8")
# The expanded verifier checks four more original objects during the pre-existing eight-row test.
# The tested field expectations, every negative result, and all thirteen legacy CLI controls stay intact.
old_reads = "Counter([(PUBLICATION, CONSUMER), *((PRODUCT, p) for p in paths)])"
new_reads = 'Counter([(PUBLICATION, CONSUMER), *((PRODUCT, p) for p in {row[2] for row in environment["P5_LEDGER_FIELDS"]})])'
assert parent_test.count(old_reads) == 1
code = parent_test.replace(old_reads, new_reads)
code = code[:code.index('print(json.dumps({"candidate_sha256"')]
ns = {"__file__": str(here / "test_candidate.py"), "__name__": "__extension_test__"}
exec(compile(code, str(here.parent / "test_candidate.py"), "exec"), ns)

frozen = "c3a1d8ec57f37c52013237b8f0169134298d4fa9"
product, publication, consumer = ns["PRODUCT"], ns["PUBLICATION"], ns["CONSUMER"]
git_object, digest, exercise = ns["git_object"], ns["digest"], ns["exercise"]
extended_rows = {
    1170: "src/trader/execution/protection.py",
    1606: "src/trader/sys/service/paper_execution.py",
    1644: "src/trader/sys/service/paper_execution.py",
    1681: "src/trader/sys/service/paper_protection_records.py",
    1682: "src/trader/sys/service/paper_protection.py",
}
working_rows = ns["expected_locations"] | extended_rows
frozen_rows = {n: p for n, p in working_rows.items() if n not in (1606, 1644, 1681)}
all_paths = set(working_rows.values())
previous = {path: digest(git_object(product, path)) for path in all_paths}
lookup = {sha: path for path, sha in previous.items()}
baseline = {p: digest(git_object(frozen, p)) for p in all_paths}
snapshot = baseline | json.loads((here / "working-hashes.json").read_text(encoding="utf-8"))
assert all(baseline[p] == previous[p] for p in ("src/trader/sys/service/paper_execution.py", "src/trader/sys/service/paper_protection_records.py"))
published_inputs = Counter([(publication, consumer), *((product, p) for p in all_paths)])
ns["current"] = baseline
assert Counter(exercise("ten observed P5 matches on frozen c3a", frozen_rows, lookup=lookup)) == published_inputs
ns["current"] = snapshot
assert all(previous[path] != snapshot[path] for path in all_paths)
assert Counter(exercise("thirteen actual historical matches with the measured worktree", working_rows, lookup=lookup)) == published_inputs
alt = ns["alternate"]
for p in sorted(set(extended_rows.values())):
    hash_literal = previous[p]
    read = lambda r, name, bad=p: alt(r, name, key=(product, bad), replacement=ns["missing"])
    exercise("missing original for " + p, {}, lookup=lookup, historical=read, expects_errors=13)
    read = lambda r, name, bad=p: alt(r, name, key=(product, bad), replacement=lambda rr, pp: git_object(rr, pp) + b"\n")
    exercise("wrong original bytes for " + p, {}, lookup=lookup, historical=read, expects_errors=13)
    exercise("live consumer of historical digest for " + p, {}, lookup=lookup,
             consumer="tests/operational_pin.py", raw=f'PIN = "{hash_literal}"\n'.encode(), expects_errors=1)
    wrong = lookup | {hash_literal: "src/trader/config/keys.py"}
    keep = {n: real for n, real in working_rows.items() if real != p}
    exercise("misattributed source for " + p, keep, lookup=wrong, expects_errors=len(working_rows) - len(keep))

for line, p in extended_rows.items():
    fields = list(ns["environment"]["P5_LEDGER_FIELDS"])
    pos = next(i for i, row in enumerate(fields) if row[0] == line)
    _, parents, target, leaf = fields[pos]
    fields[pos] = line, parents, target, "incorrect_field"
    exercise("wrong JSON key at line " + str(line), {}, lookup=lookup, fields=fields, expects_errors=13)

result = {"tested_candidate_sha256": hashlib.sha256((here / "pregate.py").read_bytes()).hexdigest(),
          "closed_ledger_control_count": len(ns["checked"]), "legacy_cli_control_count": len(ns["legacy_ns"]["RESULTS"]),
          "frozen_rows": sorted(frozen_rows), "with_working_changes_rows": sorted(working_rows),
          "classification_controls": ns["checked"], "qualifying_run": False}
(here / "test-result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print("PASS", result["closed_ledger_control_count"], "closed-ledger controls +", result["legacy_cli_control_count"], "existing CLI controls")
