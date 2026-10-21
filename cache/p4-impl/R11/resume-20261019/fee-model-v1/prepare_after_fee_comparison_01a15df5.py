"""Prepare a CACHE ONLY future comparer; never import/run product or refresh baseline."""

import ast
import hashlib
import json
from pathlib import Path

HERE = Path("C:/Users/NSDAA/CRYPTO/.cache/p4-impl/R11/resume-20261019/fee-model-v1")
original = (HERE / "capture_original_compat_b9cfb943.py").read_bytes()
assert hashlib.sha256(original).hexdigest() == "13f0415f4da5545ae299c9844652a1392410a08984d655931d465cbc3536f896"
source = original.decode("utf-8")
gather = source[source.index("    # Ordinary actual source imports;"):source.index("    manifest = {")]
gather = gather.replace(
    '    assert "paper_fee_selection" not in {field.name for field in dataclasses.fields(risk_evaluate.EvaluationPolicy)}\n',
    '    assert {"paper_fee_selection", "paper_fee_effective_at_utc_ns"}.issubset({field.name for field in dataclasses.fields(risk_evaluate.EvaluationPolicy)})\n',
)
gather = gather.replace('    assert "paper_fee_model" not in risk_replay._PayloadV2.model_fields\n', '    assert "paper_fee_model" in risk_replay._PayloadV2.model_fields\n')
prefix = '''"""UNEXECUTED post-adoption comparison; expected bytes are ORIGINAL immutable evidence.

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
'''
suffix = '''    assert list(risk_replay._Policy.model_fields) == baseline["legacy_policy_fields"]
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
    RECEIPT.write_bytes((json.dumps(receipt, indent=2) + "\\n").encode("ascii"))
    print(json.dumps({"receipt": str(RECEIPT), "sha256": sha(RECEIPT.read_bytes()), "files": len(comparisons), "mismatches": mismatches}))
    if mismatches:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
'''
result = prefix + gather + suffix
ast.parse(result)
target = HERE / "compare_original_compat_after_fee_01a15df5.py"
target.write_bytes(result.encode("utf-8"))
print(json.dumps({"path": str(target), "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                  "bytes": len(target.read_bytes()), "ast_only": True, "product_executed": False}))
