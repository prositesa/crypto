"""Independent cache-only final delta/pin/TOML/AST review; no project import."""
import ast
import difflib
import hashlib
import json
import tomllib
from pathlib import Path

BASE = Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-runtime-reconciliation")
OUT = BASE / "reference-candidate-v4"


def sha(data):
    return hashlib.sha256(data).hexdigest()


v2 = json.loads((BASE / "reference-candidate-v2/proposal.json").read_bytes())
v3 = json.loads((BASE / "reference-candidate-v3/proposal.json").read_bytes())
v4_bytes = (OUT / "source-ready.json").read_bytes()
v4 = json.loads(v4_bytes)
assert sha(v4_bytes) == "05018c31824e71fcb1637f032d67f3b6e093ba07c782021ef04dde298420ca74"
assert sha((BASE / "reference-candidate-v3/proposal.json").read_bytes()) == v4["v3_sha256"]
assert sha((BASE / "reference-candidate-v2/proposal.json").read_bytes()) == v3["v2_proposal_sha256"]
assert len(v4["records"]) == 14
pins = []
corrections = []
for row in v3["records"]:
    name = row["path"]
    original = (BASE / "reference-candidate-v3/originals" / name).read_bytes()
    earlier = (BASE / "reference-candidate-v2/originals" / name).read_bytes()
    assert original == earlier and sha(original) == row["before_sha256"]
    prior = (BASE / "reference-candidate-v2/candidate" / name).read_bytes().decode()
    expected = prior
    for change in row["v2_review_corrections"]:
        assert expected.count(change["before"]) == change.get("count", 1)
        expected = expected.replace(change["before"], change["after"])
    current = (BASE / "reference-candidate-v3/candidate" / name).read_bytes()
    assert current == expected.encode() and sha(current) == row["after_sha256"]
    final_row = next(r for r in v4["records"] if r["path"] == name)
    final = Path(final_row["candidate_path"]).read_bytes()
    if name == v4["final_delta"]["path"]:
        d = v4["final_delta"]
        assert current.decode().count(d["before"]) == d["count"] == 1
        assert current.decode().replace(d["before"], d["after"]).encode() == final
    else:
        assert final == current
    assert sha(final) == final_row["after_sha256"]
    pins.append({"path": name, "original_sha256": sha(original), "final_sha256": sha(final), "candidate_path": final_row["candidate_path"]})
    corrections.append({"path": name, "declared_v2_to_v3_corrections": len(row["v2_review_corrections"]), "exact_no_extra_delta": True})

old_name = "AR-B-01: only the admin package may reach the Credential Manager"
new_name = "AR-B-01: credential backends stay within the admin package"
name = "tests/architecture/rules/contracts.py"
old = (BASE / "reference-candidate-v3/originals" / name).read_bytes().decode()
new = next(Path(r["candidate_path"]).read_bytes().decode() for r in v4["records"] if r["path"] == name)
assert old.count(old_name) == new.count(new_name) == 1
assert ast.dump(ast.parse(old), include_attributes=False) == ast.dump(ast.parse(new.replace(new_name, old_name)), include_attributes=False)

research = []
for name in ["docs/research/binance.md", "docs/research/providers.md", "docs/research/runtime.md"]:
    original = (BASE / "reference-candidate-v3/originals" / name).read_bytes().decode().splitlines(True)
    final = next(Path(r["candidate_path"]).read_bytes().decode().splitlines(True) for r in v4["records"] if r["path"] == name)
    edits = [e for e in difflib.SequenceMatcher(None, original, final, autojunk=False).get_opcodes() if e[0] != "equal"]
    assert len(edits) == 1 and edits[0][0] == "insert" and edits[0][1] == edits[0][2] == 1
    research.append({"path": name, "entire_original_research_body_exact": True, "only_historical_header_added": True})

META = BASE / "metadata-candidate"
meta_bytes = (META / "proposal.json").read_bytes()
meta = json.loads(meta_bytes)
old = (META / "originals/pyproject.toml").read_bytes()
new = (META / "candidate/pyproject.toml").read_bytes()
assert sha(old) == meta["before_sha256"] and sha(new) == meta["after_sha256"]
assert len(meta["changes"]) == 4
expected = old.decode()
for before, after in meta["changes"]:
    assert expected.count(before) == 1
    expected = expected.replace(before, after)
assert expected.encode() == new
parsed_old, parsed_new = tomllib.loads(old.decode()), tomllib.loads(new.decode())
diffs = []


def walk(a, b, at=()):
    assert type(a) is type(b)
    if isinstance(a, dict):
        assert a.keys() == b.keys()
        for key in a:
            walk(a[key], b[key], at + (key,))
    elif isinstance(a, list):
        assert len(a) == len(b)
        for i, (x, y) in enumerate(zip(a, b)):
            walk(x, y, at + (i,))
    elif a != b:
        diffs.append({"path": list(at), "before": a, "after": b})


walk(parsed_old, parsed_new)
assert len(diffs) == 4
assert sum(d["path"][-1] == "name" for d in diffs) == 1
assert sum(d["path"][-1] == "broken_contract_guidance" for d in diffs) == 3
assert all(d["path"][:3] == ["tool", "importlinter", "contracts"] for d in diffs)
assert any(d["before"] == old_name and d["after"] == new_name for d in diffs)

receipt = {
    "status": "CLOSED_INDEPENDENT_SOURCE_REVIEW_DOCS_ONLY_FINDINGS_NONE",
    "reviewer": "/root/mv14c_review",
    "scope": "Reuse completed 14-target v2 source read; review only exact v3 corrections, v4 one-literal overlay and four TOML guidance/display strings. No source/backend acceptance.",
    "inputs": {"v4_source_ready_sha256": sha(v4_bytes), "v3_proposal_sha256": sha((BASE / "reference-candidate-v3/proposal.json").read_bytes()), "v2_proposal_sha256": sha((BASE / "reference-candidate-v2/proposal.json").read_bytes()), "metadata_proposal_sha256": sha(meta_bytes)},
    "final_reference_pins": pins,
    "exact_v2_to_v3_delta_checks": corrections,
    "v4_exact_one_literal_overlay": v4["final_delta"],
    "metadata": {"original_sha256": sha(old), "candidate_sha256": sha(new), "only_parsed_differences": diffs, "dependencies_versions_modules_contract_types_lists_and_all_other_parsed_fields_exact": True},
    "contract_fixture_AST_exact_except_one_matching_display_literal": True,
    "historical_research_integrity": research,
    "resolved_findings": [
        "R14-01 Arabic current target Linux/router/laptop-client; locally dated historical phase/auth/limits summary governed by later amendments.",
        "R14-02 current install and Phase6 use Linux deployment/IMAGE/supervisor; old provider Windows sandbox observation locally historical, Linux evidence remains required.",
        "R14-03 modified Linux disclosure explicitly adaptation rather than verbatim user quote.",
        "R14-04 quota windows heading retains original quota meaning and evidence status.",
        "R14-05 EX-RV-08 and RC-A14 retain dated Windows observations as history, explicitly require actual Linux storage proof with no donated pass.",
        "R14-06 exact original dead-man-off/no-demo clause and references retained."
    ],
    "findings": [],
    "qualification": "Documentation describes required Linux multi-container placement, not completed deployment or backend acceptance. Q-SI3-1/A3 retains CORE native vault/current KeyManager until SI9 plus independently built SI3 vault/shared KAT DATA without cross-import exceptions. Non-platform rules remain subject to RULES-PRECEDENCE/later amendments.",
    "tracked_edits_project_imports_tests_native_Git": 0,
    "new_test_or_acceptance_credit": 0,
    "NEXT": "ROOT may apply exact sealed candidates and metadata/display literal, preserve preimages and current HANDOFF/claim evidence, then publish reviewable docs PR. Actual Linux backend work remains explicitly OPEN."
}
path = OUT / "mv14-source-review.json"
path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(path), "sha256": sha(path.read_bytes()), "status": receipt["status"], "reference_targets": len(pins), "parsed_TOML_differences": len(diffs), "findings": []}, indent=2))
