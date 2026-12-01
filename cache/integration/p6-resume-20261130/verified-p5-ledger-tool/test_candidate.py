"""Exercise the candidate's actual 5b loop on released P5 Git objects and bounded negative controls."""
import ast
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

REPO = Path("C:/Users/NSDAA/CRYPTO")
TOOL = Path(__file__).with_name("pregate.py")
CONSUMER = "docs/evidence/phase-5/exit-evidence.json"
PRODUCT = "e5298ce0fc3ca2a1e6ea387ade833e6d0fc02685"
PUBLICATION = "62d262d470a7387896c45f2132e5ab33a9e0123b"
P6_HEAD = "2e60625291"
os.environ.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="safe.directory", GIT_CONFIG_VALUE_0=REPO.as_posix())


def git_object(ref, path):
    return subprocess.run(["git", "-C", str(REPO), "show", f"{ref}:{path}"], capture_output=True, check=True).stdout


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


tree = ast.parse(TOOL.read_bytes())
policy = [
    node for node in tree.body
    if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id.startswith(("ARCHIVED_", "P5_")) for t in node.targets)
    or isinstance(node, ast.FunctionDef) and node.name in {"archived_original_pin", "verified_archived_originals", "verified_p5_ledger_pins"}
]
environment = {"hashlib": hashlib, "subprocess": subprocess, "json": json}
exec(compile(ast.Module(body=policy, type_ignores=[]), str(TOOL), "exec"), environment)
main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_main_with_oracle")
start = next(i for i, n in enumerate(main.body) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "current" for t in n.targets))
section = main.body[start:start + 4]
assert isinstance(section[-1], ast.For) and "hex64.finditer" in ast.unparse(section[-1])
scan = compile(ast.Module(body=section, type_ignores=[]), str(TOOL), "exec")

paths = (
    "src/trader/sys/service/paper_recovery.py", "src/trader/risk/engine.py", "src/trader/config/keys.py",
    "src/trader/sys/service/paper_financial_source.py", "tests/unit/service/test_default_paper_execution.py",
    "src/trader/store/repos/paper.py",
)
expected_locations = {984: paths[0], 1007: paths[0], 1604: paths[1], 1642: paths[1],
                      1680: paths[2], 1684: paths[3], 2002: paths[4], 2101: paths[5]}
contents = git_object(P6_HEAD, CONSUMER)
assert contents == git_object(PUBLICATION, CONSUMER)
assert digest(contents) == "ce6595ab96d97576c86e869a402f28d11edf8b1433e72fd61eaf7d15a60e21b1"
document = json.loads(contents)
assert document["formal_phase_closed"] is True and document["product_head"] == PRODUCT
earlier = {p: digest(git_object(PRODUCT, p)) for p in paths}
current = {p: digest(git_object(P6_HEAD, p)) for p in paths}
assert all(earlier[p] != current[p] for p in paths)
subject = {sha: p for p, sha in earlier.items()}
checked = []


def exercise(label, expected_lines, *, consumer=CONSUMER, raw=contents, lookup=subject,
             historical=git_object, expects_errors=0, fields=None):
    reads = []

    def read(_root, command, spec, *, binary):
        assert command == "show" and binary is True
        ref, path = spec.split(":", 1)
        reads.append((ref, path))
        return historical(ref, path)

    old_fields = environment["P5_LEDGER_FIELDS"]
    try:
        if fields is not None:
            environment["P5_LEDGER_FIELDS"] = fields
        namespace = {**environment, "re": re, "tracked": {consumer}, "blob": {consumer: raw}.__getitem__,
                     "changed_sha": current, "stale_of": lookup, "wt": str(REPO), "git": read,
                     "MANIFEST": "src/trader_safebox/data/MANIFEST.toml", "PROTECTED_NAME": re.compile(r"(?!)"),
                     "notes": [], "failures": []}
        exec(scan, namespace)
    finally:
        environment["P5_LEDGER_FIELDS"] = old_fields
    notes = {}
    for note in namespace["notes"]:
        line, target = re.search(r":(\d+): (\S+) sha256=", note).groups()
        notes[int(line)] = target
    assert notes == expected_lines, (label, notes)
    assert len(namespace["failures"]) == expects_errors, (label, namespace["failures"])
    checked.append(label)
    return reads


reads = exercise("real closed product, published ledger, current P6 head", expected_locations)
assert Counter(reads) == Counter([(PUBLICATION, CONSUMER), *((PRODUCT, p) for p in paths)])
assert exercise("different consumer path remains current", {}, consumer="scripts/current.json", expects_errors=8) == []
assert exercise("changed consumer bytes", {}, raw=contents + b"\n", expects_errors=8) == []
assert exercise("moved JSON field", {}, raw=contents.replace(b'"current_product_sha256"', b'"different_product_sha256"'), expects_errors=8) == []
swapped = {**subject, earlier[paths[0]]: paths[1]}
exercise("same literal attributed to wrong source path", {n: p for n, p in expected_locations.items() if p != paths[0]},
         lookup=swapped, expects_errors=2)

def missing(ref, path):
    raise subprocess.CalledProcessError(128, ["git", "show", ref + ":" + path])


def alternate(ref, path, *, key, replacement):
    if (ref, path) == key:
        return replacement(ref, path)
    return git_object(ref, path)


exercise("unavailable publication", {}, historical=lambda r, p: alternate(r, p, key=(PUBLICATION, CONSUMER), replacement=missing), expects_errors=8)
exercise("changed publication blob", {}, historical=lambda r, p: alternate(r, p, key=(PUBLICATION, CONSUMER), replacement=lambda _r, _p: b"{}"), expects_errors=8)
exercise("unavailable original product blob", {}, historical=lambda r, p: alternate(r, p, key=(PRODUCT, paths[0]), replacement=missing), expects_errors=8)
exercise("wrong product revision", {}, historical=lambda r, p: git_object(P6_HEAD if r == PRODUCT else r, p), expects_errors=8)
fields = environment["P5_LEDGER_FIELDS"]
bad = list(fields)
bad[1] = (1007, ("current_open_position_cash_recovery",), paths[0], "wrong_product_sha256")
exercise("unbound JSON field in a policy entry", {}, fields=bad, expects_errors=8)
bad[1] = (984, ("current_open_position_cash_recovery",), paths[0], "current_product_sha256")
exercise("published field attributed to the wrong line", {}, fields=bad, expects_errors=8)
current_sha = earlier[paths[0]]
exercise("stale operational consumer beside the historical record", {}, consumer="tests/current_pin.py",
         raw=f'EXPECTED = "{current_sha}"\n'.encode(), expects_errors=1)

# Reuse the existing thirteen complete 5b tests unchanged. Only the tool path is redirected.
# Cut before the optional evidence-file writer, so this check never writes the canonical cache.
legacy_path = REPO / "_wf/codex-01a20b61/check_historical_pin_tool_v5.py"
legacy = legacy_path.read_text(encoding="utf-8").split("\nreport = {", 1)[0]
initial = 'TOOL = C / "_wf/claude-85437152/pregate.py"'
assert legacy.count(initial) == 1
legacy_ns = {"candidate_location": TOOL}
exec(compile(legacy.replace(initial, "TOOL = candidate_location"), str(legacy_path), "exec"), legacy_ns)
assert len(legacy_ns["RESULTS"]) == 13
print(json.dumps({"candidate_sha256": digest(TOOL.read_bytes()), "closed_ledger_controls": checked,
                  "original_cli_controls": [entry["case"] for entry in legacy_ns["RESULTS"]],
                  "qualifying_run": False}, indent=2))
