"""Prepare unexecuted Linux comparator from the immutable prior pure comparator.

Only stdlib text/AST/hash work. Never imports product, invokes a comparator,
creates a source copy, runs Docker/tests or writes baseline/actual source.
"""

import ast
import hashlib
import json
from pathlib import Path


ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = ROOT / ".cache/p4-impl/R11/resume-20261019"
HERE = BASE / "minimum-feasibility-v1"
ORIGINAL = BASE / "fee-model-v1/compare_original_compat_after_fee_01a15df5.py"
ORIGINAL_SHA = "7dd9af069530d573fc4d49c9bf676a151bcfea220d80a6ef9a97c52d9ac5b410"
TARGET = HERE / "compare_original_compat_after_minimum_linux_01a15df5.py"

PREFIX = '''"""UNEXECUTED Linux post-minimum comparison with ORIGINAL immutable expected bytes.

Run only after root adopts source3+test and pins actual host source967. The
existing runner snapshots/installs source normally at /work. This helper uses
read-only /src only for cache baseline/script/freeze. Product imports must come
from /work, with no src-path injection, source copy or module substitution.

Only explicit original pure fixtures/replay are exercised; no pytest/native
configuration/account/source collector/clock/repository/network call is made.
linux_gate run itself currently enables bridge networking; no network-isolation
claim is made. Writes only one new /scratch receipt and emits its full JSON in
the captured rawlog. Never refreshes or writes the original68 expected files.
"""

import argparse
import dataclasses
import hashlib
import json
from pathlib import Path, PurePosixPath
import sys

sys.dont_write_bytecode = True
ROOT = Path("/work")
SOURCE_MOUNT = Path("/src")
CACHE_REL = Path(".cache/p4-impl/R11/resume-20261019")
BASELINE = SOURCE_MOUNT / CACHE_REL / "fee-model-v1/original-compat-b9cfb943"
EXPECTED_MANIFEST = "43d5c527421688ef574f4cd5cb31051d645305ff5a458a198e4317ed7525af8a"
EXPECTED_EPOCH = "b9cfb94305854b3e3137b505a2b6f4b2ac2b3e99"
EXPECTED_PIN_COUNT = 967
SELF = Path(__file__).resolve()
RECEIPT = Path("/scratch/original-compat-after-minimum-linux.json")
MARKER = "MINIMUM-COMPAT-RESULT "


def sha(value):
    return hashlib.sha256(value).hexdigest()


def hex_digest(value, count):
    return type(value) is str and len(value) == count and all(c in "0123456789abcdef" for c in value)


def safe_relative(value):
    assert type(value) is str and "\\\\" not in value
    path = PurePosixPath(value)
    assert not path.is_absolute() and path.parts and ".." not in path.parts
    assert str(path) == value
    return Path(value)


def pin_sources(root, pins):
    observed = {name: sha((root / safe_relative(name)).read_bytes()) for name in pins}
    assert observed == pins, f"Source bytes differ at {root}; no product imports permitted."
    return observed


def loaded_source_origins(pins):
    origins = {}
    for name, module in tuple(sys.modules.items()):
        if name not in {"trader", "trader_domain", "tests"} and not name.startswith(("trader.", "trader_domain.", "tests.")):
            continue
        path = Path(module.__file__).resolve()
        assert path.is_relative_to(ROOT), f"Foreign ordinary module origin: {name}"
        assert path.relative_to(ROOT).as_posix() in pins, f"Unpinned actual module: {name}"
        origins[name] = str(path)
    return dict(sorted(origins.items()))


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--actual-source-freeze", required=True)
    parser.add_argument("--expected-freeze-sha256", required=True)
    parser.add_argument("--expected-host-head", required=True)
    parser.add_argument("--expected-helper-sha256", required=True)
    return parser.parse_args()


def main():
    args = arguments()
    assert sys.platform == "linux" and sys.version_info[:2] == (3, 14)
    assert Path.cwd().resolve() == ROOT
    assert SELF.is_relative_to(SOURCE_MOUNT / CACHE_REL / "minimum-feasibility-v1")
    assert not RECEIPT.exists(), "Preserve prior receipts; no overwrite."
    assert hex_digest(args.expected_freeze_sha256, 64)
    assert hex_digest(args.expected_host_head, 40)
    assert hex_digest(args.expected_helper_sha256, 64)
    helper_bytes = SELF.read_bytes()
    assert sha(helper_bytes) == args.expected_helper_sha256
    source_freeze_path = Path(args.actual_source_freeze).resolve()
    assert source_freeze_path.is_relative_to(SOURCE_MOUNT / ".cache")
    freeze_bytes = source_freeze_path.read_bytes()
    assert sha(freeze_bytes) == args.expected_freeze_sha256
    freeze = json.loads(freeze_bytes)
    assert freeze["head"] == args.expected_host_head
    pins = freeze["pins"]
    assert type(pins) is dict and len(pins) == EXPECTED_PIN_COUNT
    assert all(hex_digest(value, 64) for value in pins.values())
    required = {
        "src/trader/risk/engine.py", "src/trader_domain/risk_evaluate.py",
        "src/trader_domain/risk_verify.py", "src/trader_domain/risk_replay.py",
        "tests/unit/risk/test_engine_feasibility.py",
    }
    assert required.issubset(pins)
    before = pin_sources(ROOT, pins)
    before_mount = pin_sources(SOURCE_MOUNT, pins)
    baseline_manifest_bytes = (BASELINE / "manifest.json").read_bytes()
    assert sha(baseline_manifest_bytes) == EXPECTED_MANIFEST
    baseline = json.loads(baseline_manifest_bytes)
    assert baseline["epoch_head"] == EXPECTED_EPOCH
    assert len(baseline["files"]) == 68
    expected = {name: (BASELINE / safe_relative(name)).read_bytes() for name in baseline["files"]}
    for name, data in expected.items():
        assert sha(data) == baseline["files"][name]["sha256"]
        assert len(data) == baseline["files"][name]["bytes"]
'''

SUFFIX = '''    assert callable(risk_evaluate.evaluate_minimum)
    assert callable(risk_verify.verify_minimum_approval)
    assert len(contexts) == 8
    after = pin_sources(ROOT, pins)
    after_mount = pin_sources(SOURCE_MOUNT, pins)
    assert before == after == before_mount == after_mount
    assert list(risk_replay._Policy.model_fields) == baseline["legacy_policy_fields"]
    assert list(risk_inputs.FeeRates.model_fields) == baseline["FeeRates_fields"]
    assert list(risk_inputs.RiskInputs.model_fields) == baseline["RiskInputs_fields"]
    assert set(outputs) == set(expected)
    comparisons = {}
    for name, data in outputs.items():
        comparisons[name] = {
            "expected_original_sha256": baseline["files"][name]["sha256"],
            "observed_after_minimum_sha256": sha(data),
            "expected_original_bytes": len(expected[name]),
            "observed_after_minimum_bytes": len(data),
            "byte_equal": data == expected[name],
        }
    mismatches = [name for name, result in comparisons.items() if not result["byte_equal"]]
    assert sha((BASELINE / "manifest.json").read_bytes()) == EXPECTED_MANIFEST
    assert all((BASELINE / name).read_bytes() == data for name, data in expected.items())
    assert source_freeze_path.read_bytes() == freeze_bytes
    assert SELF.read_bytes() == helper_bytes
    assert pin_sources(ROOT, pins) == pin_sources(SOURCE_MOUNT, pins) == before
    origins = loaded_source_origins(pins)
    receipt = {
        "schema": "original-pre-fee-byte-comparison-after-minimum-linux-v1",
        "original_baseline_manifest_sha256": EXPECTED_MANIFEST,
        "original_epoch": baseline["epoch_head"],
        "host_head_from_pinned_freeze": freeze["head"],
        "host_origin_from_pinned_freeze": freeze.get("origin"),
        "host_status_from_pinned_freeze": freeze.get("status"),
        "head_evidence_origin": "Pinned host freeze metadata only; no git subprocess or invented /work Git history. Snapshot bytes are separately proved by all967 pins.",
        "actual_source_freeze": str(source_freeze_path),
        "actual_source_freeze_sha256": sha(freeze_bytes),
        "helper_sha256_before_after": sha(helper_bytes),
        "source_pin_count": len(before),
        "all_actual_source_pin_bytes_before_after_exact": before,
        "readonly_src_mount_all967_exact_before_after": before_mount == after_mount == before,
        "actual_module_origins": origins,
        "product_origin_mode": "Ordinary existing editable install from /work; only /work added for original tests package. No src-path injection, cache module loading, shadow file or sys.modules replacement.",
        "python": sys.version,
        "python_executable": sys.executable,
        "platform": sys.platform,
        "original_contexts_count": len(contexts),
        "contexts": contexts,
        "compared_original_bytefiles_count": len(comparisons),
        "comparisons": comparisons,
        "mismatches": mismatches,
        "all_68_original_bytefiles_exact": not mismatches,
        "original_baseline_unchanged": True,
        "network_isolation_claim": False,
        "scope": "One pure original legacy/default-None fixture replay/compare against immutable PRE-change bytes after minimum evaluator/verifier adoption. Not a test-suite gate, new-model/native source/currentness/admission or whole-R11 acceptance claim.",
    }
    receipt_bytes = (json.dumps(receipt, indent=2) + "\\n").encode("ascii")
    with RECEIPT.open("xb") as handle:
        handle.write(receipt_bytes)
    print(MARKER + json.dumps({
        "scratch_receipt": str(RECEIPT),
        "scratch_receipt_sha256": sha(receipt_bytes),
        "receipt": receipt,
    }, separators=(",", ":")), flush=True)
    if mismatches:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
'''


def sha(value):
    return hashlib.sha256(value).hexdigest()


def context_loop(text):
    tree = ast.parse(text)
    main_node = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main")
    loops = [
        node for node in main_node.body
        if isinstance(node, ast.For)
        and isinstance(node.target, ast.Tuple)
        and [getattr(item, "id", None) for item in node.target.elts] == ["name", "case", "version"]
    ]
    assert len(loops) == 1
    return ast.dump(loops[0], include_attributes=False)


def main():
    original_bytes = ORIGINAL.read_bytes()
    assert sha(original_bytes) == ORIGINAL_SHA
    original = original_bytes.decode("utf-8")
    core = original[original.index("    # Ordinary actual source imports;"):original.index("    after = pin_original_sources(freeze)")]
    core = core.replace(
        "from trader_domain import risk_evaluate, risk_inputs, risk_replay",
        "from trader_domain import risk_evaluate, risk_inputs, risk_replay, risk_verify",
    )
    core = core.replace(
        "for module in (risk_evaluate, risk_inputs, risk_replay):",
        "for module in (risk_evaluate, risk_inputs, risk_replay, risk_verify):",
    )
    candidate = PREFIX + core + SUFFIX
    assert context_loop(candidate) == context_loop(original)
    TARGET.write_text(candidate, encoding="utf-8", newline="\n")
    baseline = BASE / "fee-model-v1/original-compat-b9cfb943"
    manifest_bytes = (baseline / "manifest.json").read_bytes()
    assert sha(manifest_bytes) == "43d5c527421688ef574f4cd5cb31051d645305ff5a458a198e4317ed7525af8a"
    manifest = json.loads(manifest_bytes)
    assert len(manifest["files"]) == 68
    for name, item in manifest["files"].items():
        data = (baseline / name).read_bytes()
        assert sha(data) == item["sha256"] and len(data) == item["bytes"]
    helper_sha = sha(TARGET.read_bytes())
    command = (
        "C:/Python314/python.exe -I scripts/linux_gate.py run --label R11-MINIMUM-COMPAT -- "
        "/opt/venv/bin/python -I "
        "/src/.cache/p4-impl/R11/resume-20261019/minimum-feasibility-v1/compare_original_compat_after_minimum_linux_01a15df5.py "
        "--actual-source-freeze /src/.cache/p4-impl/R11/resume-20261019/minimum-feasibility-v1/compat-before.json "
        "--expected-freeze-sha256 REPLACE_WITH_ACTUAL_967_PIN_FREEZE_SHA256 "
        "--expected-host-head REPLACE_WITH_HOST_HEAD_FROM_SAME_FREEZE "
        f"--expected-helper-sha256 {helper_sha}"
    )
    plan = {
        "status": "PREPARED UNEXECUTED; cache AST/read/hash only, no product imports or Docker/tests/runtime",
        "helper": str(TARGET.relative_to(ROOT)).replace("\\", "/"),
        "helper_sha256": helper_sha,
        "adapted_original_helper_sha256": ORIGINAL_SHA,
        "original_context_generation_loop_AST_exact": True,
        "baseline_original_68_read_hash_audit_only": True,
        "baseline_manifest_sha256": sha(manifest_bytes),
        "baseline_file_count": len(manifest["files"]),
        "future_command_template_not_executed": command,
        "preconditions": [
            "Root explicitly adopts actual minimum source3 plus new test, then captures all967 host pin paths+bytes in compat-before.json; no cache/source clone.",
            "Root reviews helper and pins its SHA; replace both freeze/head placeholders from actual same host freeze. Never claim future SHA/head now.",
            "Root holds tracked source while actual run starts/completes and independently checks all967 host pins before/after; inner checks both /work and readonly /src before/after.",
            "The existing runner snapshots to /work and installs offline normally; /src is its actual readonly mount, not /source. No runner patch/new image/alternate environment.",
        ],
        "raw_evidence_after_future_run": {
            "directory": ".cache/linux-gate/R11-MINIMUM-COMPAT/run-NNNN/",
            "files": ["run.log", "summary.json"],
            "markers": ["MINIMUM-COMPAT-RESULT ", "LINUX-GATE-RESULT "],
            "require": "Outer exit0; snapshot/install/run each0; actual Linux Python3.14 runner, all967 /work and /src pins exact, /work origins, exactly8 original contexts and68 byte-equal files, baseline unchanged, empty mismatch list.",
            "receipt_extraction": "Read sole MINIMUM-COMPAT-RESULT line from completed raw run.log; parse JSON; encode (json.dumps(envelope['receipt'],indent=2)+chr(10)) ASCII and verify scratch_receipt_sha256 before saving to a NEW cache receipt. The /scratch file is ephemeral; full content survives in rawlog.",
            "head": "Use helper receipt host_head_from_pinned_freeze, not runner host summary alone; /work has no Git metadata. Host status/origin copied honestly from freeze; no implicit clean/published claim.",
        },
        "no_baseline_write_or_regeneration": True,
        "network_limit": "linux_gate run uses bridge network; helper has no network/account/native/clock/repository calls. No isolation claim.",
        "scope_limit": "68-file legacy byte compatibility only. Focused/full minimum gates, native69/18P/custody/ENTRY/evaluate/recheck/durability and wholeR11 acceptance remain separate.",
    }
    plan_path = HERE / "linux-original-compat-plan-01a15df5-v1.json"
    plan_path.write_text(json.dumps(plan, indent=2) + "\n", encoding="ascii")
    print(json.dumps({"helper": str(TARGET), "helper_sha256": helper_sha, "plan_sha256": sha(plan_path.read_bytes()), "baseline_files": len(manifest["files"])}))


if __name__ == "__main__":
    main()
