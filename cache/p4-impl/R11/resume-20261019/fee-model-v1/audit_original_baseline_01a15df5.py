"""Read-only independent byte/graph audit; no product imports or baseline rerun."""

import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = ROOT / ".cache/p4-impl/R11/resume-20261019/fee-model-v1"
BASE = HERE / "original-compat-b9cfb943"
FREEZE = ROOT / ".cache/p4-impl/R11/resume-20261019/dry-run-v1/fullgate-before.json"
EXPECTED_MANIFEST = "43d5c527421688ef574f4cd5cb31051d645305ff5a458a198e4317ed7525af8a"
EXPECTED_FREEZE = "e0effcd2080a5245d3446c62a517cf10b88135e221fe825b919b7d40566bfef3"


def sha(value):
    return hashlib.sha256(value).hexdigest()


def canonical(document):
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def main():
    manifest_bytes, freeze_bytes = (BASE / "manifest.json").read_bytes(), FREEZE.read_bytes()
    assert sha(manifest_bytes) == EXPECTED_MANIFEST
    assert sha(freeze_bytes) == EXPECTED_FREEZE
    manifest, freeze = json.loads(manifest_bytes), json.loads(freeze_bytes)
    assert manifest["source_pins_before_and_after_exact"] == freeze["pins"]
    assert len(freeze["pins"]) == 963
    observed = {path: sha((ROOT / path).read_bytes()) for path in freeze["pins"]}
    assert observed == freeze["pins"]
    assert manifest["epoch_head"] == manifest["observed_head"] == freeze["head"]
    assert manifest["original_source_freeze_sha256"] == EXPECTED_FREEZE
    files = manifest["files"]
    assert len(files) == 68
    assert {path.name for path in BASE.iterdir()} == {*files, "manifest.json"}
    for name, expected in files.items():
        data = (BASE / name).read_bytes()
        assert len(data) == expected["bytes"]
        assert sha(data) == expected["sha256"]
    assert len(manifest["contexts"]) == 8
    assert manifest["FeeRates_fields"] == ["symbol", "venue", "maker_rate", "taker_rate", "as_of_utc_ns"]
    assert "paper_fee_selection" not in manifest["EvaluationPolicy_fields"]
    assert "paper_fee_effective_at_utc_ns" not in manifest["EvaluationPolicy_fields"]
    assert "paper_fee_model" not in manifest["legacy_policy_fields"]
    for name, module_path in manifest["module_origins"].items():
        assert Path(module_path) == ROOT / "src/trader_domain" / (name.rsplit(".", 1)[1] + ".py")
    graphs = []
    for row in manifest["contexts"]:
        name = row["name"]
        wire = (BASE / (name + ".context.json")).read_bytes()
        envelope = json.loads(wire)
        assert canonical(envelope) == wire
        assert envelope["context_hash"] == row["context_hash"] == sha(canonical(envelope["payload"]))
        payload = envelope["payload"]
        assert payload["version"] == row["version"]
        decision = payload if row["version"] == 1 else payload["decision"]
        assert "paper_fee_model" not in payload
        assert "paper_fee_model" not in decision["policy"]
        assert set(decision["policy"]) == set(manifest["legacy_policy_fields"])
        policy_bytes = (BASE / (name + ".policy.canonical.json")).read_bytes()
        assert canonical(decision["policy"]) == policy_bytes
        policy_model = json.loads((BASE / (name + ".policy.model.json")).read_bytes())
        assert set(policy_model) == set(decision["policy"])
        assert (BASE / (name + ".policy-hash.txt")).read_text("ascii") == row["policy_hash"]
        answer = json.loads((BASE / (name + ".answer.canonical.json")).read_bytes())
        assert answer["verdict"]["decision"] == row["decision"]
        if row["version"] == 2:
            assert payload["expected_answer"] == answer
            assert payload["expected_answer_sha256"] == sha(canonical(answer))
        original_inputs = json.loads((BASE / (name + ".inputs.canonical.json")).read_bytes())
        assert canonical(original_inputs["fees"]) == (BASE / (name + ".fees.canonical.json")).read_bytes()
        assert set(original_inputs) == set(manifest["RiskInputs_fields"])
        explicit_nulls = sorted(key for key, value in decision["policy"].items() if value is None)
        assert explicit_nulls == row["original_explicit_null_policy_fields"]
        graphs.append({"name": name, "version": row["version"], "context_hash": row["context_hash"],
                       "decision": row["decision"], "original_nulls": explicit_nulls,
                       "raw_model_policy_equals_canonical_graph": policy_model == decision["policy"]})
    null_gate = json.loads((BASE / "v1-explicit-gate-policy-null.policy.canonical.json").read_bytes())
    null_age = json.loads((BASE / "v1-explicit-fee-age-null.policy.canonical.json").read_bytes())
    assert null_gate["gate_policy"] is None
    assert null_age["gate_policy"]["fee_max_age_ns"] is None
    assert {path: sha((ROOT / path).read_bytes()) for path in freeze["pins"]} == observed
    receipt = {
        "schema": "original-pre-fee-compat-independent-review-v1",
        "manifest_sha256": EXPECTED_MANIFEST,
        "original_freeze_sha256": EXPECTED_FREEZE,
        "observed_original_source_count": len(observed),
        "all_original_source_bytes_unchanged_during_audit": True,
        "exact_output_files_count": len(files),
        "all_output_hashes_lengths_and_complete_directory_set_match": True,
        "ordinary_actual_module_origins_verified": manifest["module_origins"],
        "capture_interpreter_observed": manifest["python"],
        "independent_canonical_context_hashes_and_original_graph_fields": graphs,
        "explicit_legacy_nulls_retained": True,
        "encoding_note": "Raw Pydantic model_json preserves original Decimal spelling; canonical graph normalizes it. Both distinct original byte forms are retained and pinned, without claiming structural spelling equality.",
        "execution_scope": "stdlib read/hash/JSON only; no product import, fixture/capture replay, account or native source operations, tests or baseline edits",
        "limitation": "This audits original Windows Python3.14.6 capture evidence. It is not an independent replay or Linux gate. Baseline bytes remain immutable; future post-change comparisons must cite these original files.",
    }
    target = HERE / "independent-original-baseline-review-01a15df5.json"
    target.write_bytes((json.dumps(receipt, ensure_ascii=True, indent=2) + "\n").encode("ascii"))
    print(json.dumps({"receipt": str(target), "sha256": sha(target.read_bytes()),
                      "files": len(files), "contexts": len(graphs), "source_pins": len(observed)}))


if __name__ == "__main__":
    main()
