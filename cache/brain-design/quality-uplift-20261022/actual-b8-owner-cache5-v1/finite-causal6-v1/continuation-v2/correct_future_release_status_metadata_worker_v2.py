"""Correct one stale future-release status and dependent metadata; preserve all preimages."""

import copy
import difflib
import hashlib
import json
from pathlib import Path


OUT = Path(__file__).resolve().parent
HERE = OUT.parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
read = lambda path: json.loads(path.read_bytes())
write = lambda path, value: path.write_bytes((json.dumps(value, indent=2, ensure_ascii=True) + "\n").encode("ascii"))
packet_path = OUT / "preparation-packet-v2.json"
evidence_path = OUT / "evidence-pins-v2.json"
plan_path = HERE / "runtime-continuation-plan-v2.json"
template_path = OUT / "runtime-release-template-v2.json"
old_packet_raw, old_evidence_raw, old_plan_raw, old_template_raw = (
    p.read_bytes() for p in (packet_path, evidence_path, plan_path, template_path))
assert sha(old_packet_raw) == "6c0d915d08ed2df80401a7defe15bab64859ead8ee35d2c00cdd583e80f661ac"
assert sha(old_evidence_raw) == "6fa91c53564d7951bdfe280279cfc8838df98c0601a4d9351b827935fe765e28"
assert sha(old_plan_raw) == "76c3ad9678c013d2d4aba464684a1daf04d746f8d99c52c9a7446a75d00a4682"
old_evidence = json.loads(old_evidence_raw)
assert len(old_evidence) == 17
history = OUT / "history-pre-five-release-status"
history.mkdir()
saved = {}
names = set(old_evidence) | {
    "continuation-v2/preparation-packet-v2.json", "continuation-v2/evidence-pins-v2.json"}
for relative in sorted(names):
    source = HERE / relative
    raw = source.read_bytes()
    if relative in old_evidence:
        assert sha(raw) == old_evidence[relative]["sha256"]
        assert len(raw) == old_evidence[relative]["bytes"]
    target = history / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    assert target.read_bytes() == raw
    saved[relative] = {"sha256": sha(raw), "bytes": len(raw),
                       "saved_path": target.relative_to(HERE).as_posix()}
write(history / "preserved-pins.json", saved)
unchanged_names = [name for name in old_evidence if name not in {
    "runtime-continuation-plan-v2.json", "continuation-v2/runtime-release-template-v2.json"}]
old_literal = b'"status": "ROOT_RELEASE_B8_FINITE_CAUSAL6_AMD_A"'
new_literal = b'"status": "ROOT_RELEASE_B8_FINITE_CAUSAL5_CONTINUATION_AMD_A"'
assert old_plan_raw.count(old_literal) == 1
new_plan_raw = old_plan_raw.replace(old_literal, new_literal, 1)
old_plan, new_plan = json.loads(old_plan_raw), json.loads(new_plan_raw)
expected = copy.deepcopy(old_plan)
assert expected["future_release_required"]["status"] == "ROOT_RELEASE_B8_FINITE_CAUSAL6_AMD_A"
expected["future_release_required"]["status"] = "ROOT_RELEASE_B8_FINITE_CAUSAL5_CONTINUATION_AMD_A"
assert expected == new_plan
assert new_plan_raw.replace(new_literal, old_literal, 1) == old_plan_raw
plan_path.write_bytes(new_plan_raw)
assert old_template_raw.count(sha(old_plan_raw).encode()) == 1
new_template_raw = old_template_raw.replace(sha(old_plan_raw).encode(), sha(new_plan_raw).encode(), 1)
template_path.write_bytes(new_template_raw)
new_template = json.loads(new_template_raw)
assert new_template["plan_sha256"] == sha(new_plan_raw)
assert new_template["required_status_on_future_root_release"] == new_plan["future_release_required"]["status"]
for relative in unchanged_names:
    assert sha((HERE / relative).read_bytes()) == old_evidence[relative]["sha256"], relative
assert sha((HERE / "run_causal5_continuation_host_worker_v2.py").read_bytes()) == "103ed0298e0bd9caa8d5fa2c2860cb4e96582a01e831b8003ac8143484437ade"
assert sha((HERE / "run_causal5_continuation_inner_worker_v2.py").read_bytes()) == "629fbffe127acfeef6c638e54a55f448ab77bf0a77f4283cd509e083484ac0d4"
proof_path = OUT / "future-release-status-only-proof-v2.json"
proof = {
    "status": "ONE_STALE_PLAN_METADATA_LITERAL_AND_DEPENDENT_PINS_ONLY_NO_CODE_CHANGE",
    "field": "future_release_required.status",
    "old": "ROOT_RELEASE_B8_FINITE_CAUSAL6_AMD_A",
    "new": "ROOT_RELEASE_B8_FINITE_CAUSAL5_CONTINUATION_AMD_A",
    "old_plan_sha256": sha(old_plan_raw), "new_plan_sha256": sha(new_plan_raw),
    "one_literal_raw_inverse_exact": True, "whole_JSON_after_single_field_update_exact": True,
    "template_only_plan_digest_changed": True,
    "old17_plus_packet_and_evidence_all_saved_raw_exact": saved,
    "host_inner_diff_inverse_code_and_all_other_prepared_files_raw_exact": True,
    "unchanged_evidence_paths": unchanged_names,
    "original_source_mutants_tests_config_or_runtime_changes": False,
    "functional_executions_imports_collection_or_new_cases": 0,
    "old_plan_diff": "continuation-v2/plan-v1-to-continuation-v2.diff remains the immutable historical pre-statusfix diff; the new metadata delta is separate.",
}
assert not proof_path.exists()
write(proof_path, proof)
diff_path = OUT / "future-release-status-only-v2.diff"
assert not diff_path.exists()
diff_path.write_bytes("".join(difflib.unified_diff(
    old_plan_raw.decode().splitlines(keepends=True), new_plan_raw.decode().splitlines(keepends=True),
    fromfile="preserved-pre-five-release-status-plan", tofile="final-five-release-status-plan")).encode())
packet = json.loads(old_packet_raw)
packet["plan"]["sha256"], packet["plan"]["bytes"] = sha(new_plan_raw), len(new_plan_raw)
packet["future_release_status_metadata_correction"] = {
    "proof_path": proof_path.relative_to(HERE).as_posix(), "proof_sha256": sha(proof_path.read_bytes()),
    "history_path": history.relative_to(HERE).as_posix(),
    "old_packet_sha256": sha(old_packet_raw), "old_evidence_sha256": sha(old_evidence_raw),
    "old_prepared_evidence_count_preserved": 17,
    "only_one_plan_field_and_dependent_pins_changed": True,
    "host103e_inner629f_all_sources_diff_inverse_code_unchanged": True,
}
files = {name: HERE / name for name in old_evidence}
files.update({p.relative_to(HERE).as_posix(): p for p in history.rglob("*") if p.is_file()})
for path in (Path(__file__), proof_path, diff_path):
    files[path.relative_to(HERE).as_posix()] = path
evidence = {name: {"sha256": sha(path.read_bytes()), "bytes": path.stat().st_size}
            for name, path in sorted(files.items())}
write(evidence_path, evidence)
packet["evidence_manifest"]["sha256"] = sha(evidence_path.read_bytes())
packet["evidence_manifest"]["bytes"] = evidence_path.stat().st_size
packet["evidence_count"] = len(evidence)
write(packet_path, packet)
print(json.dumps({"packet_sha256": sha(packet_path.read_bytes()), "plan_sha256": sha(new_plan_raw),
    "template_sha256": sha(new_template_raw), "evidence_sha256": sha(evidence_path.read_bytes()),
    "evidence_count": len(evidence), "old_preserved_files": len(saved)}))
