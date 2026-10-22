"""Independent artifact-only final canonical namespace review; no product import."""

import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


packet_path = HERE / "packet.json"
assert sha(packet_path) == "a41a2d74dcf31b5ae907b7fbb96ffeae0edd74bb0274f0f3e0a7fcf1f809537f"
packet = read(packet_path)
assert len(packet["evidence_pins"]) == 166
assert len(packet["external_pins"]) == 14
for relative, expected in packet["evidence_pins"].items():
    path = HERE / relative
    assert path.resolve().is_relative_to(HERE)
    assert sha(path) == expected, relative
for relative, expected in packet["external_pins"].items():
    path = ROOT / relative
    assert path.resolve().is_relative_to(ROOT / ".cache")
    assert sha(path) == expected, relative

early = HERE / "namespace-source-independent-peer-r11-v1.json"
assert sha(early) == "a5efb00d10780d60e81f9e2fe860e64bca41a916a4e7f7a99899aeef4b00c0f0"
pins = read(HERE / "pins.json")
assert pins == packet["source33_pins"] and len(pins) == 33
assert len(packet["exact_new4"]) == 4 and len(packet["base29_raw_exact"]) == 29
for relative, expected in pins.items():
    assert sha(HERE / "source" / relative) == expected
for relative, evidence in packet["base29_raw_exact"].items():
    assert sha(ROOT / evidence["path"]) == evidence["sha256"] == pins[relative]
    assert (HERE / "source" / relative).read_bytes() == (ROOT / evidence["path"]).read_bytes()
assert set(packet["exact_new4"]) | set(packet["base29_raw_exact"]) == set(pins)
for name in ("grounding", "context"):
    assert not (HERE / "source/src/trader_harness/providers" / (name + ".py")).exists()
assert pins["src/trader_harness/providers/dispatch.py"] == "8fa028aa3d14f52f8e0d6819f1ea70a79216a60c5891b1e49b7edc5426d3d168"

static = read(HERE / "runs/run0001/receipt.json")
runtime = read(HERE / "runs/run0002/receipt.json")
assert sha(HERE / "runs/run0001/receipt.json") == "7a3716d8c5be16777a50d808e74e04411a8881e8b0d7473876e824cf8b84a902"
assert sha(HERE / "runs/run0002/receipt.json") == "8f68c0d953317d868ecf65a83bf99c96b017796a60a5db912b0ef6450d12fa55"
raws = {}
for folder, receipt, label in [("run0001", static, "statics"), ("run0002", runtime, "pytest-B")]:
    run = HERE / "runs" / folder
    source_inventory = {p.relative_to(run / "source").as_posix(): sha(p)
                        for p in (run / "source").rglob("*") if p.is_file()}
    assert source_inventory == receipt["source_before"] == receipt["source_after"] == pins
    assert receipt["exit"] == 0 and receipt["image"] == "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
    assert receipt["platform"] == "linux/amd64" and receipt["network"] == "none"
    assert receipt["root_project_mount"] is False and receipt["account_mounts"] is False
    command = receipt["command"]
    assert command[:2] == ["docker", "run"]
    assert command[command.index("--user") + 1] == "1000:1000"
    assert command[command.index("--network") + 1] == "none"
    assert command[command.index("--memory") + 1] == "512m"
    assert "--read-only" in command and "--pull=never" in command
    mounts = [command[i + 1] for i, value in enumerate(command) if value == "--mount"]
    assert len(mounts) == 2 and all(str(run) in value and value.endswith(",readonly") for value in mounts)
    assert (run / "run_inner.py").read_bytes() == (HERE / "run_inner.py").read_bytes()
    stdout = (run / (label + ".stdout.txt")).read_bytes()
    stderr = (run / (label + ".stderr.txt")).read_bytes()
    assert hashlib.sha256(stdout).hexdigest() == receipt["stdout_sha256"]
    assert hashlib.sha256(stderr).hexdigest() == receipt["stderr_sha256"] and stderr == b""
    text = stdout.decode("utf-8")
    records = [json.loads(line.removeprefix("CANONICAL_RESULT ")) for line in text.splitlines()
               if line.startswith("CANONICAL_RESULT ")]
    assert records == [receipt["proof"]]
    assert receipt["proof"]["source_pins"] == pins
    assert receipt["proof"]["machine"] == "x86_64" and receipt["proof"]["uid"] == 1000
    assert receipt["proof"]["home"] == "/home/tester"
    assert receipt["proof"]["python"].startswith("3.14.8 ")
    assert receipt["proof"]["external_network_model_account_actions"] is False
    raws[folder] = {"stdout": receipt["stdout_sha256"], "stderr": receipt["stderr_sha256"]}

proof = static["proof"]
assert len(proof["tools"]) == 3 and [row["exit"] for row in proof["tools"]] == [0, 0, 0]
for row in proof["tools"]:
    for channel in ("stdout", "stderr"):
        assert hashlib.sha256(row[channel].encode("utf-8")).hexdigest() == row[channel + "_sha256"]
assert proof["tools"][0]["command"][1] == "check"
assert proof["tools"][1]["command"][1:3] == ["format", "--check"]
assert "--strict" in proof["tools"][2]["command"]
assert proof["architecture_findings"] == [] and proof["scanner_exemptions_or_grants"] == []
assert len(proof["architecture_helper_pins"]) == 7
for relative, expected in proof["architecture_helper_pins"].items():
    assert sha(ROOT / relative) == expected
    assert sha(HERE / "runs/run0001/architecture-helpers" / relative) == expected

proof = runtime["proof"]
assert proof["exit"] == 0 and proof["cases"] == 33
assert proof["failures"] == proof["errors"] == proof["skips"] == 0
assert proof["deselected"] == [] and proof["leg"] == "B" and proof["utf8_mode"] == 1
assert proof["dispatch_loaded_only_by_test_fixtures"] is True
assert proof["old_harness_grounding_context_not_loaded"] is True
assert proof["whole138_or_old87_execution_claim"] is False
selected = read(HERE / "selected-node-families.json")
assert selected == proof["selected_families"] and len(selected) == len(set(selected)) == 12
assert len(proof["collected"]) == len(set(proof["collected"])) == 33
families = Counter(node.removeprefix("::").split("[", 1)[0] for node in proof["collected"])
assert dict(families) == packet["runtime"]["family_case_counts"]
selected_families = {node.split("::", 1)[1] for node in selected}
assert set(families) == selected_families
grounding_count = sum(families[node.split("::", 1)[1]] for node in selected if "test_brain_grounding.py::" in node)
context_count = sum(families[node.split("::", 1)[1]] for node in selected if "test_brain_context.py::" in node)
assert (grounding_count, context_count) == (17, 16)
assert proof["collected"] == packet["runtime"]["collected_ids"]
prod = proof["production_import"]
assert prod == runtime["production_import_proof"] == packet["runtime"]["fresh_production_import_before_test_fixtures"]
for key in ("no_harness_or_core_or_tests_loaded", "single_error_class_and_function_binding",
            "shared_original_B1_B2_classes_and_policy_defaults", "canonical_class_module_names"):
    assert prod[key] is True
raw = (HERE / "runs/run0002/pytest-B.stdout.txt").read_text(encoding="utf-8")
imports = [json.loads(line.removeprefix("CANONICAL_IMPORT_RESULT ")) for line in raw.splitlines()
           if line.startswith("CANONICAL_IMPORT_RESULT ")]
assert imports == [prod]
assert raw.index("CANONICAL_IMPORT_RESULT ") < raw.index("33 passed in ") < raw.index("CANONICAL_RESULT ")
assert re.search(r"(?m)^33 passed in [0-9.]+s$", raw)
inner = (HERE / "run_inner.py").read_text(encoding="utf-8")
assert inner.index('importlib.import_module("trader_domain.brain_grounding")') < inner.index('print("CANONICAL_IMPORT_RESULT ')
assert inner.index('print("CANONICAL_IMPORT_RESULT ') < inner.index("    import pytest") < inner.index("    code = pytest.main(")
assert 'ET.parse(report)' in inner and 'item.module.__file__' in inner and 'item.originalname' in inner

out = {
    "status": "CLEAR_CACHE_CANONICAL_NEW4_SOURCE_AND_COMPLETED_33_FOCUSED_X64_B_ARTIFACTS",
    "packet": {"path": packet_path.relative_to(ROOT).as_posix(), "sha256": sha(packet_path)},
    "independent_review": "Final artifact inspection and stdlib hash/AST/metadata checks only; no product import, pytest, tools, Docker, model or external call rerun.",
    "evidence_pins_checked": 166, "external_pins_checked": 14,
    "source33_and_both_run_snapshots_exact": True, "base29_original_raw_exact": True,
    "source_namespace_peer": {"path": early.name, "sha256": sha(early), "reuse_basis": "Identical final NEW4/source33 bytes; own earlier independent full AST/import graph review remains limited to source."},
    "new4": packet["exact_new4"],
    "statics": {"receipt_sha256": sha(HERE / "runs/run0001/receipt.json"), "ruff_check": 0, "ruff_format_check": 0, "mypy_strict4": 0, "original_HYG_scope_findings": [], "scanner_exemptions": []},
    "runtime": {"receipt_sha256": sha(HERE / "runs/run0002/receipt.json"), "image": runtime["image"], "platform": "linux/amd64", "leg": "B", "python": "3.14.8", "fresh_production_import_before_test_fixtures": True, "selected_existing_families": 12, "actual_passed": 33, "grounding": 17, "context": 16, "failures": 0, "errors": 0, "skips": 0, "deselected": 0, "collected_ids": proof["collected"], "family_case_counts": dict(families), "module_identity_and_default_bindings": "One canonical grounding exception/function, same original B1/B2 classes/default policy checked before pytest import; dispatch present later only as raw-exact test fixture."},
    "raw_hashes": raws,
    "harness_review": "Read complete original outer and frozen inner helper; only two cache mounts read-only, isolated immutable Linux image, no network/accounts/root checkout mount; source hashes before/after; selected exact node families and module-origin pins; JUnit counts read in container and corroborated by raw 33 passed output. JUnit XML is transient, not an additional persisted evidence artifact.",
    "findings": [],
    "actual_adoption": False, "canonical138_runtime": False, "old87_runtime_reexecution": False,
    "whole_or_full_R11_acceptance": False,
    "limits": packet["limits"] + ["Current actual whole run remains pending; no partial whole raw was read and no actual source/SAME2 edit or additional whole observer was performed for this review."]
}
target = HERE / "completed-artifact-independent-peer-r11-v1.json"
assert not target.exists()
target.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": target.relative_to(ROOT).as_posix(), "sha256": sha(target), "status": out["status"]}))
