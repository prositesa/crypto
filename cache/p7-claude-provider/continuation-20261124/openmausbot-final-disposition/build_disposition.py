"""Static evidence reconciliation only; never imports project/runtime source."""

import ast
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

REPO = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
P7 = OUT.parent
UP = REPO / ".cache/external-components-20261107/current-phase56/p6-openmausbot"
HEAD = "6680ffb9fb9031a2554e5178874b230a86728fbf"
OLD = "d307a65f38d85e8ba7d52ebb0664043155fd1863"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def blob(head: str, path: str) -> bytes:
    return subprocess.run(
        ["git", "show", f"{head}:{path}"], cwd=REPO, check=True, capture_output=True
    ).stdout


def nodes(data: bytes) -> dict:
    return {
        n.name: {
            "line": n.lineno,
            "end_line": n.end_lineno,
            "ast_sha256": sha(ast.dump(n, include_attributes=False).encode()),
        }
        for n in ast.walk(ast.parse(data))
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }


def artifact(path: Path, expected: str | None = None) -> dict:
    data = path.read_bytes()
    digest = sha(data)
    if expected is not None:
        assert digest == expected, path
    return {"path": str(path), "bytes": len(data), "sha256": digest}


old = read_json(P7 / "openmausbot-current-evidence.json")
reference = read_json(UP / "P6_REFERENCE_QUALIFICATION.json")
rows = []
all_sources = []
all_controls = []
for row in old["rows"]:
    source_rows = []
    for source in row["current_source"]:
        path = source["path"]
        current = blob(HEAD, path)
        prior = blob(OLD, path)
        assert sha(prior) == source["sha256"]
        equality = sha(current) == sha(prior)
        anchors = {}
        for name in source.get("named_nodes_unchanged", {}):
            before = nodes(prior)[name]
            after = nodes(current)[name]
            anchors[name] = {**after, "same_ast_as_reference_delivery": before["ast_sha256"] == after["ast_sha256"]}
            assert anchors[name]["same_ast_as_reference_delivery"], (path, name)
        assert equality, path
        item = {"path": path, "git_blob": subprocess.run(["git", "rev-parse", f"{HEAD}:{path}"], cwd=REPO, check=True, capture_output=True, text=True).stdout.strip(), "sha256": sha(current), "same_whole_file_as_reference_delivery": equality, "anchors": anchors}
        source_rows.append(item)
        all_sources.append(item)
    controls = []
    for control in row["controls"]:
        path = control["path"]
        current = blob(HEAD, path)
        current_nodes = nodes(current)
        anchors = []
        for anchor in control["nodes"]:
            current_anchor = current_nodes[anchor["name"]]
            assert current_anchor["ast_sha256"] == anchor["ast_sha256"], control["literal_selector"]
            anchors.append({"name": anchor["name"], **current_anchor, "same_ast_as_historical_qualification": True})
        assert sha(current) == control["sha256"], path
        item = {"literal_selector": control["literal_selector"], "sha256": sha(current), "same_whole_file_as_historical_qualification": True, "anchors": anchors}
        controls.append(item)
        all_controls.append(item)
    ref_row = next(r for r in reference["rows"] if r["id"] == row["id"])
    upstream = []
    for item in ref_row.get("upstream_primary", []):
        retained = artifact(UP / "upstream" / item["path"], item["sha256"])
        upstream.append({**retained, "upstream_path": item["path"], "url": item["url"]})
    rows.append({"id": row["id"], "topic": row["topic"], "disposition": "REFERENCE_ONLY", "current_consumed_source": source_rows, "existing_controls_reused": controls, "pinned_upstream_rechecked": upstream})

# A saved synthetic experiment is evidence for the unchanged production boundary.
# Its derivative module need not become part of the shared runtime source.
direct_inputs = [
    "src/trader_domain/brain_catalog.py",
    "src/trader_domain/brain_cli.py",
    "src/trader_domain/brain_specs.py",
    "src/trader_domain/brain_wire.py",
    "tests/unit/brain/cli_fixtures.py",
    "tests/unit/brain/owned_fault_fixture.py",
    "tests/fixtures/brain/claude_cli/s01-schema-valid.json",
]
synthetic_inputs = []
for path in direct_inputs:
    before = blob(OLD, path)
    current = blob(HEAD, path)
    synthetic_inputs.append({"path": path, "reference_sha256": sha(before), "current_sha256": sha(current), "same_whole_file": current == before})

reason_old = nodes(blob(OLD, "src/trader_domain/brain_wire.py"))["BrainReason"]
reason_now = nodes(blob(HEAD, "src/trader_domain/brain_wire.py"))["BrainReason"]
assert reason_old["ast_sha256"] == reason_now["ast_sha256"]

quota_receipt = REPO / ".cache/integration/receipts/P7-QUOTA-PRECEDENCE-B2-20261124.json"
receipt = read_json(quota_receipt)
assert receipt["identity"] == "PROVEN_CLEAN_AND_UNCHANGED" and receipt["exit"] == 0
assert receipt["before"]["head"] == OLD == receipt["after"]["head"]
mutant = read_json(P7 / "quota-mutant.json")
assert mutant["status"] == "MUTANT_KILLED_EXPECTED_RED"
assert (mutant["failed"], mutant["passed"]) == (1, 1)
proof = read_json(UP / "SOURCE_PROOF.json")
assert proof["all28_capture_source_prefixes_match"]

licenses = []
for path in ["LICENSE", "NOTICE", "enterprise/LICENSE", "third_party/t3-code/LICENSE"]:
    licenses.append(artifact(UP / "upstream" / path))

data = {
    "utc": datetime.now(UTC).isoformat(),
    "status": "COMPLETED_REFERENCE_ONLY_DISPOSITION_PHASE_RUNTIME_OPEN",
    "scope": "Phase7 allocated OpenMausBot reference obligation, rows01/02/09/10/12/13/14; not a native or phase acceptance result",
    "current_shared_source": HEAD,
    "reference_delivery_source": OLD,
    "pinned_upstream": reference["upstream_commit"],
    "reference_runtime_or_dependencies_adopted": False,
    "source_copied": False,
    "useful_completed_gap": "Rejected-quota plus later valid successful Claude answer had no direct paired reference control. Existing production already prioritized success. Saved explicitly SYNTHETIC derivative and failed-call companion passed through the real parser/classifier; reversed-priority mutant was killed. The shared source retains the same whole production files and existing control bodies.",
    "source_observations": len(all_sources),
    "all_source_observations_whole_byte_equal": all(s["same_whole_file_as_reference_delivery"] for s in all_sources),
    "existing_control_selectors": len(all_controls),
    "all_control_bodies_and_files_equal": True,
    "historical_reference_counts": {"comparison_rows": proof["row_count"], "literal_selectors": proof["literal_test_selector_count"], "capture_digest_prefixes": 28},
    "rows": rows,
    "synthetic_experiment": {
        "input_provenance": "SYNTHETIC derivative of OUR CAPTURED S01; never a new vendor capture",
        "saved_module": "tests/unit/brain/test_claude_quota_precedence.py",
        "saved_module_source": OLD,
        "saved_module_sha256": sha(blob(OLD, "tests/unit/brain/test_claude_quota_precedence.py")),
        "module_required_in_shared_runtime": False,
        "proof_reuse_limit": "Original exact-source result only; static comparison below qualifies unchanged direct input bytes, not a rerun on the shared head or a transitive/full runtime gate.",
        "direct_inputs": synthetic_inputs,
        "changed_direct_file_qualification": {"path": "src/trader_domain/brain_wire.py", "consumed_symbol": "BrainReason", "current_anchor": reason_now, "same_consumed_symbol_ast": True, "actual_whole_file_delta": "Added current-account STATUS v2 DATA models and related frame codec support; no BrainReason change. The original experiment remains qualified only at its original head, not reissued on current source."},
        "qualifying_receipt": artifact(quota_receipt),
        "qualifying_archive": artifact(REPO / ".cache/integration/run-logs/P7-QUOTA-PRECEDENCE-B2-20261124.zip", "7233ca32e4087dd8a28f2d636b418a0b31d21d1c0f70954414716def24a11261"),
        "result": "2PASS0.43s; zero other outcomes; required A empty",
        "mutant_summary": artifact(P7 / "quota-mutant.json"),
        "mutant_archive": artifact(Path(mutant["archive"]), mutant["archive_sha256"]),
        "mutant_result": "1 expected FAIL/1PASS0.49s; diagnostic causal evidence, not qualifying GREEN",
    },
    "review_reused": artifact(P7 / "integrated-review.json", "e8681a37954eec4a54a02714f5f94e633e56917fb646c9d4894c2ab25ee69be4"),
    "reference_artifacts_reused": [artifact(UP / "P6_REFERENCE_QUALIFICATION.json"), artifact(UP / "SOURCE_PROOF.json"), artifact(P7 / "openmausbot-current-evidence.json", "acaade009b3c0e7f5ebd55c0e4fcab57cd8dfd05a6c85c015de48fbe081d66cd")],
    "license_files": licenses,
    "license_disposition": "Root Apache-2.0; enterprise NOT_SELECTED; relevant egress reference retains T3 MIT/NOTICE. No implementation copied, installed dependency, enterprise feature or new permission granted.",
    "unchanged_open_phase_acceptance": [
        "Actual UID/IMAGE/helper/runner no-tools and OS isolation through B6/S01-S26 and T-S controls",
        "Original native child retirement, cancellation, restart/recovery and real cleanup",
        "Original B12 all-process network/approved-host/HTTPS/private-route/exchange-denial policy; reference generic-public policy not adopted",
        "Root installed-tree observation, current release pins, activation and rollback",
        "Official user-only account/sign-in/canary at approved P7/P8 session, including genuine missing pin-specific quota semantics where required",
        "Prior5/6 acceptance, whole gates, final review/ordinary merge, official release/deploy, phase exit registration and memory",
    ],
    "execution": "Static git/read/hash/AST and retained evidence reconciliation only. No project import/test, SSH/native job, provider request, install or deployment.",
}
(OUT / "disposition-6680.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"output": str(OUT / "disposition-6680.json"), "sha256": sha((OUT / "disposition-6680.json").read_bytes()), "sources": len(all_sources), "selectors": len(all_controls), "direct_input_equal": [s["path"] for s in synthetic_inputs if s["same_whole_file"]], "direct_input_changed": [s["path"] for s in synthetic_inputs if not s["same_whole_file"]]}, indent=2))
