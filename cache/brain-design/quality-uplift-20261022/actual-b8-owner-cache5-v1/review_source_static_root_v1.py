"""Root source/static review of private B8 NEW5; no product imports/tests."""
import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
assert ROOT.name == "CRYPTO"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
packet_path = HERE / "source-static-preparation-packet-linux-01a16039-v1.json"
assert sha(packet_path) == "4a7cdd8e08b859bfda4a69b0accb3ee1945fd475de31d4b15beaf1c4f098800f"
packet = load(packet_path)
for name, digest in packet["basis"].items():
    assert sha(HERE.parent / name) == digest
evidence_path = HERE / packet["evidence_pins_file"]
assert sha(evidence_path) == packet["evidence_pins_sha256"]
evidence = load(evidence_path)
assert len(evidence) == packet["evidence_files"] == 268
for name, digest in evidence.items():
    assert sha(HERE / name) == digest, name
source, frozen = HERE / "source", HERE / packet["frozen_snapshot"]
pins = packet["source_pins"]
assert len(pins) == 29
for directory in (source, frozen):
    assert {p.relative_to(directory).as_posix(): sha(p) for p in directory.rglob("*") if p.is_file()} == pins
originals = packet["original_raw_dependencies"]
assert len(originals) == 24
assert all(sha(ROOT / name) == pins[name] == digest for name, digest in originals.items())
new = set(pins) - set(originals)
expected_new = {
    "src/trader/agent/brain/__init__.py", "src/trader/agent/brain/prompts.py",
    "src/trader/agent/brain/check.py", "tests/unit/brain/test_prompt_binding.py",
    "tests/unit/brain/test_output_check_owner.py"}
assert new == expected_new and all(not (ROOT / name).exists() for name in new)
init = ast.parse((source / "src/trader/agent/brain/__init__.py").read_bytes())
assert len(init.body) == 1 and isinstance(init.body[0], ast.Expr) and isinstance(init.body[0].value, ast.Constant)
for name in new:
    ast.parse((source / name).read_bytes())
statics_path = HERE / packet["statics_receipt"]
assert sha(statics_path) == packet["statics_receipt_sha256"] == "892119ac9308759e4a26d0cdaaa125f0c79963ea6cad42c7ad7f6acce75433d7"
statics = load(statics_path)
assert statics["status"] == "GREEN_SOURCE_STATIC_ONLY"
assert statics["source_files"] == 28 and set(statics["new_files"]) == expected_new
assert statics["config_sha256"] == pins["pyproject.toml"] == sha(ROOT / "pyproject.toml")
rows = statics["rows"]
assert len(rows) == 16 and all(row["exit"] == 0 for row in rows)
for row in rows:
    label = row["label"]
    for stream in ("stdout", "stderr"):
        path = statics_path.parent / (label + "." + stream)
        assert sha(path) == row[stream + "_sha256"]
    if label.endswith("-ruff"):
        assert load(statics_path.parent / (label + ".stdout")) == []
    if label.endswith("-format-preparation"):
        filename = row["argv"][row["argv"].index("--stdin-filename") + 1]
        assert sha(statics_path.parent / (label + ".stdout")) == pins[filename] == row["stdin_sha256"]
mypy = rows[-1]
assert mypy["label"] == "strict-mypy" and "--strict" in mypy["argv"] and "--no-incremental" in mypy["argv"]
assert "Success: no issues found in 5 source files" in (statics_path.parent / "strict-mypy.stdout").read_text()
assert packet["source_scanner_findings"] == []
assert {(r["path"], r["rule"]) for r in packet["expected_nonclear_package_findings"]} == {
    ("src/trader/agent/brain/prompts.py", "SCOPE-EMPTY"),
    ("src/trader/agent/brain/check.py", "SCOPE-EMPTY")}
forecast = sum(row["AST_forecast_only"] for rows in packet["test_forecast"].values() for row in rows)
assert forecast == packet["forecast_cases_not_collected"] == 65
assert all(packet["runtime"][key] == 0 for key in ("product_imports", "pytest_collection", "functional_runs", "old_52_139_87_reruns"))
assert packet["runtime"]["actual_source_modified"] is False
out = HERE / "source-static-completed-root-review-v1.json"
assert not out.exists()
report = {
    "status": "ROOT_CACHE_NEW5_SOURCE_STATIC_REVIEW_CLOSED_RUNTIME_NOT_GRANTED",
    "packet_sha256": sha(packet_path), "evidence268_raw_exact": True,
    "source29_frozen29_exact": True, "original24_actual_raw_exact": True,
    "exact_NEW5_absent_from_actual": True,
    "final_ruff5_format5_strict5_private_closure28_config29_zero": True,
    "old_statics_RED_epochs_retained": packet["source_static_history"],
    "source_HYG_scope_findings": [],
    "actual_CFE_S01_package_findings_NONCLEAR": packet["expected_nonclear_package_findings"],
    "source_review": [
        "Original full pack_bytes is embedded as canonical evidence_pack; SelfReview-only change keeps MarketSHA but changes full pack/text/frame hashes.",
        "Original request identity checked before rendering; captured canonical context validates the same immutable header-inclusive offered frame; no caller validator or second parser.",
        "One pending reservation occurs before ports, is released by its owning finally only, and distinct-ID reentry is rejected without corrupting the first request; seen IDs fence retry only within this owner lifetime.",
        "Explicit supplied C9 values are reapplied after BEGIN at actual handoff; no timeout default, renewed deadline, new UTC or role/provider capability is selected.",
        "Exact original response codec/type/caps and canonical result context precede release; transport ABSTAIN, parser Abstain and Parsed NO_TRADE remain distinct.",
        "BEGIN failure prevents handoff; cancel/finish preserve first active BaseException identity; completed-sink ordinary/control failure releases no CheckedCallFacts; owned sensitive aliases are dropped on refusal.",
        "Native immutable journal correlation is observational only: no fabricated AI_CALL/BrainCallResult/ABSTAIN/UTC for local refusal; private real result remains unreleased until terminal sink returns."
    ],
    "NEW65_AST_forecast_only": forecast,
    "functional_or_collection_credit": 0,
    "runtime_grant": False,
    "actual_activation_or_phase_waiver": False,
    "limits": packet["blocking_outside_cache_scope"] + packet["semantic_boundaries"],
    "next": "Different source/static peer review, then a separate reviewed cache-only runtime harness/release for these two NEW modules; original old52/139/87 evidence is not rerun."
}
out.write_bytes((json.dumps(report, indent=2) + "\n").encode())
print(json.dumps({"path": str(out), "sha256": sha(out), "evidence": len(evidence),
                  "forecast_only": forecast, "runtime_granted": False}))
