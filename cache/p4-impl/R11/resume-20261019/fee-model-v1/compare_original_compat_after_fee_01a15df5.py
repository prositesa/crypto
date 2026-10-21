"""UNEXECUTED post-adoption comparison; expected bytes are ORIGINAL immutable evidence.

No account/native/network/source collector/clock/repository operation or test run.
Requires an explicit actual-source freeze, then uses the same original pure case
builders to compare 68 outputs BYTE FOR BYTE with PRE-change baseline files.
It cannot regenerate/overwrite baseline or bless changed expected hashes.
"""

import dataclasses
import hashlib
import json
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = ROOT / ".cache/p4-impl/R11/resume-20261019/fee-model-v1"
BASELINE = HERE / "original-compat-b9cfb943"
EXPECTED_MANIFEST = "43d5c527421688ef574f4cd5cb31051d645305ff5a458a198e4317ed7525af8a"
RECEIPT = HERE / "original-compat-after-fee-comparison-01a15df5.json"


def sha(value):
    return hashlib.sha256(value).hexdigest()


def pin_original_sources(freeze):
    pins = {path: sha((ROOT / path).read_bytes()) for path in freeze["pins"]}
    assert pins == freeze["pins"]
    return pins


def main():
    assert len(sys.argv) == 3 and sys.argv[1] == "--actual-source-freeze"
    assert not RECEIPT.exists(), "Keep prior comparison receipts; do not silently overwrite."
    source_freeze_path = Path(sys.argv[2]).resolve()
    assert source_freeze_path.is_relative_to(ROOT / ".cache")
    freeze_bytes = source_freeze_path.read_bytes()
    freeze = json.loads(freeze_bytes)
    before = pin_original_sources(freeze)
    baseline_manifest_bytes = (BASELINE / "manifest.json").read_bytes()
    assert sha(baseline_manifest_bytes) == EXPECTED_MANIFEST
    baseline = json.loads(baseline_manifest_bytes)
    assert len(baseline["files"]) == 68
    expected = {name: (BASELINE / name).read_bytes() for name in baseline["files"]}
    for name, data in expected.items():
        assert sha(data) == baseline["files"][name]["sha256"]
        assert len(data) == baseline["files"][name]["bytes"]
    # Ordinary actual source imports; no sys.modules replacement or cache module loading.
    sys.path.insert(0, str(ROOT))
    from tests.unit.risk.input_support import make_fees, make_inputs
    from tests.unit.risk.test_r10_replay_context import _case as original_v1_case
    from tests.unit.risk.test_r11_context_v2 import _RELEASE, _capture, _case as original_v2_case
    from trader_domain import risk_evaluate, risk_inputs, risk_replay
    from trader_domain.canonical_json import canonical_bytes
    from trader_domain.risk_records import GENESIS_HASH, plain

    for module in (risk_evaluate, risk_inputs, risk_replay):
        assert Path(module.__file__).resolve() == ROOT / "src/trader_domain" / (module.__name__.split(".")[-1] + ".py")
    assert {"paper_fee_selection", "paper_fee_effective_at_utc_ns"}.issubset({field.name for field in dataclasses.fields(risk_evaluate.EvaluationPolicy)})
    assert "paper_fee_model" not in risk_replay._Policy.model_fields
    assert "paper_fee_model" in risk_replay._PayloadV2.model_fields
    outputs = {}
    contexts = []

    def save(name, value):
        assert name not in outputs
        outputs[name] = value

    def canonical(value):
        return canonical_bytes(plain(value))

    fees, inputs = make_fees(), make_inputs()
    save("original-feerates-model.json", fees.model_dump_json().encode("utf-8"))
    save("original-feerates-canonical.json", canonical(fees))
    save("original-riskinputs-model.json", inputs.model_dump_json().encode("utf-8"))
    save("original-riskinputs-canonical.json", canonical(inputs))
    legacy = original_v1_case()
    assert legacy[5].gate_policy is not None
    cases = [
        ("v1-entry", legacy, 1),
        ("v1-explicit-gate-policy-null", (*legacy[:5], dataclasses.replace(legacy[5], gate_policy=None)), 1),
        ("v1-explicit-fee-age-null", (*legacy[:5], dataclasses.replace(
            legacy[5], gate_policy=dataclasses.replace(legacy[5].gate_policy, fee_max_age_ns=None))), 1),
        *((f"v2-{kind}", original_v2_case(kind), 2)
          for kind in ("entry", "clipped", "protection", "dry-entry", "dry-protection")),
    ]
    for name, case, version in cases:
        answer = risk_evaluate.evaluate(*case)
        stored_policy = risk_replay._Policy.of(case[5])
        save(name + ".policy.canonical.json", canonical(stored_policy))
        save(name + ".policy.model.json", stored_policy.model_dump_json().encode("utf-8"))
        save(name + ".policy-hash.txt", case[5].policy_hash.encode("ascii"))
        save(name + ".inputs.canonical.json", canonical(case[1]))
        save(name + ".fees.canonical.json", canonical(case[1].fees))
        save(name + ".answer.canonical.json", canonical(answer))
        if version == 1:
            context = risk_replay.DecisionContext.capture(
                *case, record_prev_hash=GENESIS_HASH, record_at_utc_ns=case[1].now_utc_ns
            )
            replayed = context.replay()
            record = replayed.record.to_json().encode("ascii")
        else:
            context = _capture(case, expected=answer)
            record = context.cited_record().to_json().encode("ascii")
            replayed = context.replay(
                expected_context_hash=context.context_hash,
                expected_release_sha256=_RELEASE,
                expected_record_bytes=record,
            )
        assert canonical(replayed.answer) == canonical(answer)
        wire = context.to_bytes()
        save(name + ".context.json", wire)
        save(name + ".record.json", record)
        policy_document = json.loads(outputs[name + ".policy.canonical.json"])
        contexts.append({
            "name": name, "version": version, "context_hash": context.context_hash,
            "policy_hash": case[5].policy_hash, "derived_hash": case[4].derived_hash,
            "decision": answer.verdict.decision.value,
            "approved_quantity": None if answer.verdict.approved_quantity is None else str(answer.verdict.approved_quantity),
            "original_explicit_null_policy_fields": sorted(k for k, v in policy_document.items() if v is None),
        })
    after = pin_original_sources(freeze)
    assert before == after
    assert list(risk_replay._Policy.model_fields) == baseline["legacy_policy_fields"]
    assert list(risk_inputs.FeeRates.model_fields) == baseline["FeeRates_fields"]
    assert list(risk_inputs.RiskInputs.model_fields) == baseline["RiskInputs_fields"]
    assert set(outputs) == set(expected)
    comparisons = {}
    for name, data in outputs.items():
        comparisons[name] = {
            "expected_original_sha256": baseline["files"][name]["sha256"],
            "observed_after_fee_sha256": sha(data),
            "expected_original_bytes": len(expected[name]),
            "observed_after_fee_bytes": len(data),
            "byte_equal": data == expected[name],
        }
    mismatches = [name for name, result in comparisons.items() if not result["byte_equal"]]
    # A future comparison may only read the original baseline, never regenerate
    # or edit it, including when a mismatch exposes a production regression.
    assert sha((BASELINE / "manifest.json").read_bytes()) == EXPECTED_MANIFEST
    assert all((BASELINE / name).read_bytes() == data for name, data in expected.items())
    assert pin_original_sources(freeze) == before
    receipt = {
        "schema": "original-pre-fee-byte-comparison-v1",
        "original_baseline_manifest_sha256": EXPECTED_MANIFEST,
        "original_epoch": baseline["epoch_head"],
        "observed_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip(),
        "actual_source_freeze": str(source_freeze_path),
        "actual_source_freeze_sha256": sha(freeze_bytes),
        "all_actual_source_pin_bytes_before_after_exact": before,
        "actual_module_origins": {module.__name__: str(Path(module.__file__).resolve()) for module in (risk_evaluate, risk_inputs, risk_replay)},
        "python": sys.version,
        "original_contexts_count": len(contexts),
        "compared_original_bytefiles_count": len(comparisons),
        "comparisons": comparisons,
        "mismatches": mismatches,
        "all_68_original_bytefiles_exact": not mismatches,
        "original_baseline_unchanged": True,
        "scope": "Pure existing legacy/default-None fixture compare against immutable PRE-change bytes; no new-code expected golden regeneration, product test cache dependency, native source/clock/account activity or whole-R11 claim.",
    }
    RECEIPT.write_bytes((json.dumps(receipt, indent=2) + "\n").encode("ascii"))
    print(json.dumps({"receipt": str(RECEIPT), "sha256": sha(RECEIPT.read_bytes()), "files": len(comparisons), "mismatches": mismatches}))
    if mismatches:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
