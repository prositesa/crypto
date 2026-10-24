"""Offline native180 RED causal/provenance audit; no project imports or test reruns."""

import ast
import hashlib
import json
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = ROOT / ".cache/continuation-20261024/linux-archives"
RUN = BASE / "P4-INTEGRATED-COUNT"
SOURCE = RUN / "source"
RAW = SOURCE / ".cache/linux-gate/P4-INTEGRATED-COUNT/run-0001"
OUT = Path(__file__).resolve().parent / "causal-matrix.json"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def git(*args):
    return subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=ROOT, capture_output=True, check=True).stdout


def function_pin(base, path, name):
    raw = (base / path).read_bytes()
    tree = ast.parse(raw)
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
    return {"line": node.lineno, "end_line": node.end_lineno, "ast_sha256": hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest()}


assert not OUT.exists(), f"Refusing to overwrite {OUT}"
raw_paths = [RUN / "gate-P4-INTEGRATED-COUNT.log", RUN / "gate-P4-INTEGRATED-COUNT-result.json", RAW / "failures.json", RAW / "summary.json", RAW / "pytest-A.log", RAW / "pytest-B.log"]
before = {str(path): sha(path) for path in raw_paths}
summary = read(RAW / "summary.json")
wrapper = read(RUN / "gate-P4-INTEGRATED-COUNT-result.json")
failures = read(RAW / "failures.json")["failures"]
ledger = read(SOURCE / "scripts/linux_ledger.json")
ledger_rows = {(row["id"], row["kind"], row["leg"], row["fingerprint"]): row for row in ledger["pytest"]}
accepted, new = [], []
for failure in failures:
    key = (failure["id"], failure["kind"], failure["leg"], failure["fingerprint"])
    if key in ledger_rows:
        accepted.append({**failure, "owner": ledger_rows[key]["owner"]})
    else:
        new.append(failure)
assert len(accepted) == 16 and len(new) == 252
by_leg = {leg: {f["id"]: f for f in new if f["leg"] == leg} for leg in ("A", "B")}
assert set(by_leg["A"]) == set(by_leg["B"])
assert all(by_leg["A"][key]["fingerprint"] == by_leg["B"][key]["fingerprint"] for key in by_leg["A"])
assert len(by_leg["A"]) == 126
doc_files = {"tests/unit/brain/test_catalog.py", "tests/unit/config/test_documented_names.py", "tests/unit/config/test_history_keys.py", "tests/unit/config/test_hub_keys.py", "tests/unit/config/test_market_data_keys.py", "tests/unit/risk/test_reason_codes.py"}
clusters = {"GLOSSARY_MERGE_TRUNCATION": [], "VENUE_BINARY_BRANCH_REGISTRY": [], "OKX_EXACT_STREAM_HOST_ACCOUNTING": [], "STANDALONE_R10_COUNT_GOLDEN": []}
for node in sorted(by_leg["A"]):
    file = node.split("::", 1)[0]
    cluster = "GLOSSARY_MERGE_TRUNCATION" if file in doc_files else "VENUE_BINARY_BRANCH_REGISTRY" if file == "tests/architecture/test_venue_static.py" else "OKX_EXACT_STREAM_HOST_ACCOUNTING" if file == "tests/unit/ctl/test_market_scope.py" else "STANDALONE_R10_COUNT_GOLDEN" if file == "tests/unit/risk/test_r10_record_golden.py" else None
    assert cluster is not None, node
    clusters[cluster].append({"id": node, "fingerprint_both_legs": by_leg["A"][node]["fingerprint"], "native_assertion_lines": by_leg["A"][node]["lines"]})
assert [len(clusters[k]) for k in clusters] == [122, 1, 2, 1]
provenance = []
for ref in ("0525a5d58", "68bdaa5a7^", "68bdaa5a7", "d9fd1e4f9^1", "d9fd1e4f9^2", "d9fd1e4f9", "180f343db", "b9096e80e"):
    raw = git("show", ref + ":docs/GLOSSARY.md")
    text = raw.decode("utf-8")
    lines = text.splitlines()
    provenance.append({"ref": ref, "resolved_head": git("rev-parse", ref).decode().strip(), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), "line_count": len(lines), "has_section_2_13": "### 2.13" in text, "has_section_2_14": "### 2.14" in text, "has_KR1_five_code_append": "Kraken plan KR1 (P4 amendment 10) appends five codes" in text, "last_line": lines[-1]})
fixture_path = "tests/fixtures/risk/r10-approved-check-v1.json"
fixture_raw = (SOURCE / fixture_path).read_bytes()
body = json.loads(fixture_raw)
original_hash = body.pop("record_hash")
count_rows = [row for row in body["verdict"]["utilization"] if row["code"] == "RISK.LIMIT_OPEN_POSITIONS"]
assert len(count_rows) == 1
before_count = dict(count_rows[0])
assert before_count["used"] == "0.001" and before_count["headroom_after"] == "5.999" and before_count["limit"] == "6"
count_rows[0].update(used="1", headroom_after="5")
counterfactual = hashlib.sha256(json.dumps(body, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")).hexdigest()
assert original_hash == "ef77487eaaf090086a6c84c8b73aa83dbd24f47130cbd475152637b07f1ba011"
assert counterfactual == "0a0fc932e75c7e5adedd2993f593bcae22397a0efa8b5ab4c908a961da264e9d"
man180 = read(RUN / "manifest.json")
assembled = BASE / "P4-H4-ASSEMBLED"
man909 = read(assembled / "manifest.json")
comparison_paths = ["docs/GLOSSARY.md", "tests/unit/brain/test_catalog.py", "tests/unit/config/test_documented_names.py", "tests/unit/config/test_history_keys.py", "tests/unit/config/test_hub_keys.py", "tests/unit/config/test_market_data_keys.py", "tests/unit/risk/test_reason_codes.py", "tests/unit/ctl/test_market_scope.py", "src/trader/adapters/okx/settings.py", "tests/architecture/test_venue_static.py", "tests/unit/risk/test_r10_record_golden.py", fixture_path]
source_comparison = [{"path": p, "180": man180["files"][p], "b909": man909["files"][p], "same": man180["files"][p] == man909["files"][p]} for p in comparison_paths]
assert all(row["same"] for row in source_comparison)
function_comparison = {}
for path, name in (("src/trader_domain/risk_verify.py", "approval_pool_requirement_usd"), ("src/trader_domain/risk_evaluate.py", "_cap_use")):
    old = function_pin(SOURCE, path, name)
    current = function_pin(assembled / "source", path, name)
    assert old["ast_sha256"] == current["ast_sha256"]
    function_comparison[f"{path}::{name}"] = {"180": old, "b909": current, "same_ast": True}
payload = {
    "status": "READ_ONLY_NATIVE_RED_126_UNIQUE_CAUSES_MAPPED_NO_RERUN_OR_FIX",
    "created_utc": datetime.now(timezone.utc).isoformat(),
    "head": wrapper["head"],
    "wrapper": wrapper,
    "native_summary_path": str(RAW / "summary.json"),
    "raw_paths_sha256_before": before,
    "raw_paths_sha256_after": {str(path): sha(path) for path in raw_paths},
    "native_counts": summary["counts"],
    "native_verdict": summary["verdict"],
    "actual_new_findings": len(summary["findings"]),
    "new_unique_failures": len(by_leg["A"]),
    "A_B_same_new_nodeids_and_fingerprints": True,
    "accepted_ledger_rows_exact": [{"id": row["id"], "kind": row["kind"], "leg": row["leg"], "owner": row["owner"], "fingerprint": row["fingerprint"]} for row in accepted],
    "accepted_known_debt": "Exactly16pytest ledger rows (5fail+3collect perleg) remain accepted, distinct from252newfindings. Tools raw has onlythe6previouslyacceptedL6/L7mypyerrors. No ledger changes/waivers.",
    "cluster_counts": {key: len(value) for key, value in clusters.items()},
    "clusters": clusters,
    "glossary_cause": {"source_fact": "Frozen input itself truncates afterKR1code table, missing2.13/2.14andalllatersections. Not a pytest-order mutation or runtime cache leak.", "provenance": provenance, "damaging_merge": git("show", "-s", "--format=%H %P", "d9fd1e4f9").decode().strip(), "conclusion": "Bothmergeparentscomplete. KR1commit68bdaa andd9secondparentpreservealltail+KR1append. d9mergefirstcreates1047line truncatedblob. Reconcilecomplete0525 firstparentwith17lineKR1delta plusapprovedR14latertext; rootownsclaimedrestore, not this audit.", "focused_evidence": {"windows_catalogue_log": str(ROOT / ".cache/continuation-20261024/kr1/windows-catalogue.log"), "sha256": sha(ROOT / ".cache/continuation-20261024/kr1/windows-catalogue.log"), "result": "545PASS validoncompleteKR1branch; laterd9mergechangedGLOSSARYbytes,so oldcheckdoesnotcertifytruncatedintegration. Itisnotrelabelledasfalseorrefreshed."}},
    "standalone_golden_cause": {"fixture": fixture_path, "fixture_sha256": hashlib.sha256(fixture_raw).hexdigest(), "test": "tests/unit/risk/test_r10_record_golden.py::test_current_complete_approved_check_record_matches_every_literal_golden_byte", "native_assertion_line": 57, "native_pre_hash_assertions_passed": ["POLICY_HASH", "DERIVED_HASH", "INPUTS_HASH"], "original_record_hash": original_hash, "native_actual_record_hash": counterfactual, "literal_count_row_before": before_count, "in_memory_counterfactual_only": {"used": "1", "headroom_after": "5", "limit_unchanged": "6"}, "stdlib_hash_after_only_two_literal_leaf_changes": counterfactual, "explanation": "Atquantity0.001,a newinstrumentcounts1. SameapprovedH2count-use semantics alreadyreviewed fortest_determinism75cases,but standaloneD6literalfixture/test remainedold. No financial source or fixture was modified here; raw actualhashmatches thetwo-literal-leaf independentcounterfactual exactly. Finalpin/fixtureupdate requires rootreview/claim, neverblindhashrefresh."},
    "assembled_b909_same_causal_inputs": {"head": man909["head"], "source_paths": source_comparison, "critical_functions": function_comparison, "conclusion": "All4causalclustersremaininb909; H3/R14sixexpectedpathassemblydoesnotrepairtheseindependentinputs. No freshrepro neededtoestablishthatbyte/AST identity."},
    "remaining_architecture_ownership": "kr4_reviewread-onlydiagnosesVEN1guardedbranchandexactOKXhostpair; no duplicatefixes by thisagent.",
    "limits": "Readrawtracesandfrozenfiles/Gitobjects only. Actualnative traceback pathsare/work/tests/...andgate snapshot1255files; fullgate didnotrecordper-testmodule__file__proof,so no stronger import-originclaim invented. No tests/mutants/product/docs/Gitmutations or wholegatereruns.",
}
assert payload["raw_paths_sha256_before"] == payload["raw_paths_sha256_after"]
OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(OUT), "sha256": sha(OUT), "clusters": payload["cluster_counts"], "accepted_exact": len(accepted), "new_leg_findings": len(new), "native_gold_hash_two_leaf_proof": counterfactual, "raws_unchanged": True}))
