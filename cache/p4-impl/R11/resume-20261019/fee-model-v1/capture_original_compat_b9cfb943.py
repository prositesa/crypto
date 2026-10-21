"""UNEXECUTED original-byte capture proposal; run only after root authorization.

Uses existing pure fixtures and original published-b9cf sources. No account,
native configuration, source collector, network, repository or clock operation.
All payloads are gathered/validated in RAM; only a new cache evidence directory
is written. It refuses post-fee sources and never replaces an earlier baseline.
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
DESTINATION = HERE / "original-compat-b9cfb943"
FREEZE = ROOT / ".cache/p4-impl/R11/resume-20261019/dry-run-v1/fullgate-before.json"
EXPECTED_FREEZE = "e0effcd2080a5245d3446c62a517cf10b88135e221fe825b919b7d40566bfef3"
EPOCH_HEAD = "b9cfb94305854b3e3137b505a2b6f4b2ac2b3e99"
SOURCES = (
    "src/trader_domain/risk_evaluate.py", "src/trader_domain/risk_verify.py",
    "src/trader_domain/risk_replay.py", "src/trader_domain/risk_inputs.py",
    "src/trader_domain/risk_records.py", "src/trader_domain/risk_verdict.py",
    "tests/unit/risk/engine_support.py", "tests/unit/risk/family_support.py",
    "tests/unit/risk/input_support.py", "tests/unit/risk/support.py",
    "tests/unit/risk/gate_support.py", "tests/unit/risk/test_r10_replay_context.py",
    "tests/unit/risk/test_r11_context_v2.py",
)


def sha(value):
    return hashlib.sha256(value).hexdigest()


def pin_original_sources(freeze):
    assert all(path in freeze["pins"] for path in SOURCES)
    pins = {path: sha((ROOT / path).read_bytes()) for path in freeze["pins"]}
    assert pins == freeze["pins"]
    return pins


def main():
    assert sys.argv[1:] == ["--capture-original-only"], "Root must explicitly authorize original capture."
    assert not DESTINATION.exists(), "Original baseline already exists: never overwrite or refresh it."
    freeze_bytes = FREEZE.read_bytes()
    assert sha(freeze_bytes) == EXPECTED_FREEZE
    freeze = json.loads(freeze_bytes)
    assert freeze["head"] == EPOCH_HEAD
    before = pin_original_sources(freeze)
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
    assert "paper_fee_selection" not in {field.name for field in dataclasses.fields(risk_evaluate.EvaluationPolicy)}
    assert "paper_fee_model" not in risk_replay._Policy.model_fields
    assert "paper_fee_model" not in risk_replay._PayloadV2.model_fields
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
    manifest = {
        "schema": "original-pre-fee-compat-capture-v1",
        "epoch_head": EPOCH_HEAD,
        "observed_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip(),
        "original_source_freeze_sha256": EXPECTED_FREEZE,
        "source_pins_before_and_after_exact": before,
        "python": sys.version,
        "module_origins": {m.__name__: str(Path(m.__file__).resolve()) for m in (risk_evaluate, risk_inputs, risk_replay)},
        "FeeRates_fields": list(risk_inputs.FeeRates.model_fields),
        "RiskInputs_fields": list(risk_inputs.RiskInputs.model_fields),
        "EvaluationPolicy_fields": [field.name for field in dataclasses.fields(risk_evaluate.EvaluationPolicy)],
        "legacy_policy_fields": list(risk_replay._Policy.model_fields),
        "contexts": contexts,
        "files": {name: {"bytes": len(value), "sha256": sha(value)} for name, value in outputs.items()},
        "scope": "Exact original pre-fee bytes from the existing published-b9cf source graph and its pure synthetic fixtures. Not a new-code self-roundtrip, native source evidence, account action or whole-R11 acceptance.",
        "future_comparison_rule": "After fee adoption, compare every unchanged legacy/default-None policy/input/FeeRates/v1/v2 context/answer/record byte against these frozen files and original hashes; never overwrite or regenerate the expected baseline. Optional new model semantics need separate new tests and must not edit frozen V1 definitions.",
    }
    DESTINATION.mkdir(parents=True)
    for name, value in outputs.items():
        (DESTINATION / name).write_bytes(value)
    manifest_path = DESTINATION / "manifest.json"
    manifest_path.write_bytes((json.dumps(manifest, indent=2, ensure_ascii=True) + "\n").encode("ascii"))
    print(json.dumps({"manifest": str(manifest_path), "sha256": sha(manifest_path.read_bytes()),
                      "files": len(outputs), "contexts": len(contexts), "original_sources_exact": True}))


if __name__ == "__main__":
    main()
