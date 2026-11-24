"""Finish bounded historical evidence disposition from actual Git/results/archives only."""

import hashlib
import io
import json
import re
import subprocess
import zipfile
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
NOW = "4c2399027f0b965601146b8a547e6bbeddbb40fd"
OLD = "98632d9da499b2ce39e69dac3a424396fcd31a38"
LATER = "e45dc55ee42bbe0cc7f895c64247dcbb7f705ce3"


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def inventory(head, path):
    rows = git("ls-tree", "-r", head, "--", path).decode().splitlines()
    return {line.split("\t", 1)[1]: line.split("\t", 1)[0] for line in rows}


archives = []
for label in ("PRE-P6-SIMPLIFY2-B", "PRE-P6-SIMPLIFY2-A", "PRE-P6V-E45-B"):
    path = ROOT / ".cache/integration/qualifications" / label / "result.json"
    raw = path.read_bytes()
    result = json.loads(raw)
    canonical_receipt = Path(result["receipt"]).read_bytes()
    with zipfile.ZipFile(Path(result["archive"])) as saved:
        receipt = saved.read("receipts/" + label + ".json")
        stdout = saved.read("receipts/" + label + ".stdout.txt").decode(errors="replace")
        pre = saved.read("workflow/pregate.stdout.txt").decode()
    actual = json.loads(receipt)
    assert canonical_receipt == receipt
    assert actual["state"] == "TERMINAL" and actual["exit"] == 0 and actual["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
    assert actual["before"]["head"] == actual["after"]["head"] == result["head"]
    prefix = "PREGATE-AFFECTED " if result["leg"] == "B" else "PREGATE-LEG-A "
    selected = [json.loads(line[len(prefix):]) for line in pre.splitlines() if line.startswith(prefix)]
    assert len(selected) == 1 and selected[0] == result["required"]
    passed_lines = re.findall(r"(?m)^.*?\b(\d+) passed(?:, ([^\r\n]*?))? in ([0-9.]+)s.*$", stdout)
    archives.append({"label": label, "head": result["head"], "leg": result["leg"], "result": str(path), "result_sha256": sha(raw), "receipt": result["receipt"], "receipt_sha256": sha(receipt), "receipt_matches_archived_actual_bytes": True, "status": result["status"], "identity": result["identity"], "worktree_removed": result["worktree_removed"], "archive": result["archive"], "archive_sha256": result["archive_sha256"], "pytest_passed_line_fields": passed_lines[-3:], "required": result["required"], "scope_matches_actual_archived_pregate": True, "CRC": "Original verified archive reused; no duplicate CRC"})

immutable_inputs = {}
for path in ("tests/fixtures/brain", "deps/locks"):
    old = inventory(OLD, path)
    late = inventory(LATER, path)
    now = inventory(NOW, path)
    assert late == now
    raw = json.dumps(now, sort_keys=True, separators=(",", ":")).encode()
    changed_before_e45 = sorted(name for name in set(old) | set(late) if old.get(name) != late.get(name))
    immutable_inputs[path] = {"file_count": len(now), "git_inventory_sha256": sha(raw), "held_from_e45_to_4c239": True, "also_held_from_98632": old == now, "changed_between_98632_and_later_GREEN_e45": changed_before_e45, "fixture_or_lock_contents_read": False}

same_source = []
for path in ("tests/unit/brain/test_fixture_conformance.py", "tests/unit/brain/test_prep_claude.py", "tests/unit/brain/test_runner.py", "tests/unit/brain/cli_fixtures.py", "tests/unit/brain/owned_fault_fixture.py", "src/trader_domain/brain_cli.py", "src/trader_domain/brain_specs.py", "src/trader_harness/providers/claude/prep.py", "src/trader_harness/supervisor/env.py", "src/trader_harness/supervisor/runner.py", "tests/conftest.py"):
    original, later, current = (git("show", head + ":" + path) for head in (OLD, LATER, NOW))
    assert original == later == current
    same_source.append({"path": path, "sha256": sha(current), "held_from_98632_through_e45_and_4c239": True})

read = json.loads((OUT / "READ.json").read_bytes())
needed = sorted({row["path"] for record in read["closures"].values() for row in record["all_python_rows"]})
batch = subprocess.run(["git", "cat-file", "--batch"], cwd=ROOT, input="".join(LATER + ":" + path + "\n" for path in needed).encode(), capture_output=True, check=True).stdout
stream = io.BytesIO(batch)
later_rows = {}
for path in needed:
    header = stream.readline().strip().split()
    if header[-1] == b"missing":
        later_rows[path] = None
    else:
        size = int(header[-1])
        later_rows[path] = stream.read(size)
        assert stream.read(1) == b"\n"
changed_current = {}
for target, record in read["closures"].items():
    changed = []
    for row in record["all_python_rows"]:
        path = row["path"]
        late = later_rows[path]
        later_sha = sha(late) if late is not None else None
        if later_sha != row["current_sha256"]:
            changed.append({"path": path, "later_e45_sha256": later_sha, "current_sha256": row["current_sha256"]})
    changed_current[target] = {"conservative_python_closure_count": record["module_count"], "changes_since_later_GREEN_e45": changed, "current_qualified_runtime_reuse": "NOT_PROVEN_BY_RAW_CLOSURE", "limit": "Conservative all-AST import closure including lazy/TYPE_CHECKING and package init; no claim every changed module executes every selected test"}

result = {"format": "p7.provider-conformance-historical-green-disposition.v1", "current_head": NOW, "historical_98632_head": OLD, "later_GREEN_head": LATER, "actual_qualified_records": archives, "raw_unchanged_inputs_reusable_at_their_original_scope": {"source": same_source, "inventories": immutable_inputs}, "current_runtime_closure": changed_current, "first_concrete_conformance_difference_since_later_GREEN": {"path": "src/trader_safebox/gate/peers.py", "difference": "_MATRIX_SHA256690db588... becomes168ebf787...; the corpus owned-fault observer imports the peer/auth closure", "other_changed_reachable_modules": ["src/trader_domain/market_models.py", "src/trader_domain/venues.py"], "pyproject": "Only setuptools package discovery/static portal package-data additions; not a pytest option/lock change"}, "decision": "Reuse the immutable corpus/parsers/prep/runner source and historical GREEN records honestly, but do not call current runtime qualification GREEN solely from unchanged test bodies. A bounded original current-source DIAG is justified for changed import/config closure unless a newer actual scoped receipt covers it.", "runtime_tests_Docker_SSH_product_imports_source_or_docs_changes": False}
(OUT / "REUSE_DISPOSITION.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"artifact_sha256": sha((OUT / "REUSE_DISPOSITION.json").read_bytes()), "records": [{"label": row["label"], "head": row["head"], "passes": row["pytest_passed_line_fields"], "archive_sha256": row["archive_sha256"]} for row in archives], "unchanged_inventory": immutable_inputs, "changes_since_e45": {path: [row["path"] for row in body["changes_since_later_GREEN_e45"]] for path, body in changed_current.items()}}, indent=2))
