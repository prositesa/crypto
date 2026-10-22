"""Completed actual15 native focused audit only; no test/tool/product import rerun."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
RUN = ROOT / ".cache/linux-gate/R11-DOWNWARD-NATIVE-FOCUSED/run-0001"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def git(*args):
    return subprocess.check_output(["git", "-c", "core.fsmonitor=false", *args], cwd=ROOT).decode().strip()


adoption_path = HERE / "actual15-adoption-and-freeze.json"
assert sha(adoption_path) == "ecee7d05ce6079970964ff168b4e1aa54fc8344887eff4955a63dec210ecfcbb"
adoption = read(adoption_path)
claim_path = HERE / "joint15-claim.json"
assert sha(claim_path) == adoption["claim_sha256"] == "7b4de84d824e4f4ecfb392a65d3aee15feaad29d22cb6e03f29a1011ef9a3b73"
claim = read(claim_path)
assert claim["paths15"] == adoption["paths15"] and len(claim["paths15"]) == 15
head = adoption["published_claim_head"]
assert head == "d45870d90f5a29e512cab2d07cac39dd5cbc7297"
pins = adoption["actual_expected980_pins"]
before = claim["preclaim_tracked976_pins"]
assert len(pins) == 980 and len(before) == 976
assert set(pins) == set(before) | set(claim["paths15"])
assert adoption["snapshot_expected981_files"] == 981
assert adoption["shared_memory_pins"] == claim["shared_memory_pins"] and len(adoption["shared_memory_pins"]) == 2
assert pins["docs/HANDOFF.md"] == claim["postclaim_handoff_sha256"]
for name, expected in before.items():
    if name not in claim["paths15"] and name != "docs/HANDOFF.md":
        assert pins[name] == expected
for name, row in claim["paths15"].items():
    assert pins[name] == row["candidate_sha256"] == sha(Path(row["candidate"]))
    if row["preimage_sha256"] is None:
        assert name not in before and not (HERE / "actual15-preimages" / name).exists()
    else:
        assert before[name] == row["preimage_sha256"] == sha(HERE / "actual15-preimages" / name)
extra = adoption["ignored_extra_file_pins_hash_only_no_config_content"]
assert set(extra) == {".claude/settings.local.json"}
inventory_path = ROOT / ".cache/p4-impl/R11/resume-20261019/native-configured-binding-v1/observe_whole_freeze_v1.py"
assert sha(inventory_path) == "e8f7f1071444916de33f7ce55385b8cd4d8aee08d58003f7d21cf2b090834a9e"
inventory = runpy.run_path(str(inventory_path), run_name="metadata_inventory_only")["inventory"]


def stable():
    assert all(sha(ROOT / name) == expected for name, expected in pins.items())
    assert all(sha(Path(name)) == expected for name, expected in adoption["shared_memory_pins"].items())
    assert all(sha(ROOT / name) == expected for name, expected in extra.items())
    assert inventory() == set(pins) | set(extra)
    assert set(git("ls-files").splitlines()) == set(before)
    assert git("rev-parse", "HEAD") == git("rev-parse", "origin/main") == head
    assert git("status", "--porcelain") == adoption["status_porcelain"]


stable()
native_base = HERE.parent / "native-quality-downward-binding-v1"
native_peer_path = native_base / "candidate6-final-source-statics-independent-peer-r11-v2.json"
assert sha(native_peer_path) == "cb26252b44210017702838a0b80e98df0e76c14ad34c2eb814be48b04fa45cbb"
native_peer = read(native_peer_path)
native6 = native_peer["candidate6_pins"]
assert len(native6) == 6 and all(pins[name] == expected for name, expected in native6.items())
funding_peer_path = HERE.parent / "coin-m-funding-history-v1/source9-static-independent-peer-r11-v1.json"
assert sha(funding_peer_path) == "ede9b4637f14efd110420e14be56c2bde8ba100e5e60f23679365b02e752c98d"
funding9 = read(funding_peer_path)["candidate9_pins"]
assert len(funding9) == 9 and not set(native6) & set(funding9)
assert set(native6) | set(funding9) == set(claim["paths15"])
assert all(pins[name] == expected for name, expected in funding9.items())
host_path = HERE / "native-focused-host-result.json"
assert sha(host_path) == "17e3ccc469f6cd9362325350c735059bb7f8b740a90c183ce250570e15edd409"
host = read(host_path)
assert host["exit"] == 0 and host["suite"] == "native"
assert host["freeze_sha256"] == sha(adoption_path) and host["component_or_whole_acceptance"] is False
joint_path = HERE / "joint-focused-host-result.json"
assert sha(joint_path) == "4205615937cd81fddf38db45ea106fad340c29b966f514d33cbfcb3bc2a416d9"
joint = read(joint_path)
assert joint["status"] == "BOTH_FOCUSED_TERMINAL" and joint["all980_SAME2_inventory981_hashonly_head_status_exact"]
assert len(joint["results"]) == 2 and {x["suite"]: x["exit"] for x in joint["results"]} == {"native": 0, "funding": 1}
assert host in joint["results"] and joint["combined_whole_pending"]
selectors = [
    "tests/unit/ctl/test_native_quality_producer.py",
    "tests/unit/marketdata/test_native_quality_inputs.py",
    "tests/unit/ctl/test_native_quality_operation_binding.py",
    "tests/unit/marketdata/test_static_rules.py",
    "tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract",
    "tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src",
    "tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src",
]
expected_command = ["C:/Python314/python.exe", "-I", "scripts/linux_gate.py", "pytest", "--label", "R11-DOWNWARD-NATIVE-FOCUSED", "--leg", "B", "--", "--tb=line", "-vv", *selectors]
assert host["command"] == expected_command
summary_path = RUN / "summary.json"
summary = read(summary_path)
assert summary["head"] == head and summary["label"] == "R11-DOWNWARD-NATIVE-FOCUSED"
assert summary["verdict"] == "GREEN" and summary["findings"] == []
raw_path = RUN / "pytest-B.log"
raw_bytes = raw_path.read_bytes()
raw = raw_bytes.decode("utf-8")
records = [json.loads(line.removeprefix("LINUX-GATE-RESULT ")) for line in raw.splitlines() if line.startswith("LINUX-GATE-RESULT ")]
assert len(records) == 1
record = records[0]
assert {name: summary[name] for name in record} == record
assert record["python"] == "3.14.8" and record["machine"] == "x86_64"
assert set(record["steps"]) == {"snapshot", "install", "pytest-B"}
assert all(x["exit"] == 0 for x in record["steps"].values())
assert record["steps"]["snapshot"]["files"] == 981 and record["steps"]["snapshot"]["skipped"] == 0
assert record["steps"]["pytest-B"]["report"] == {"exit_status": 0, "outcomes": {"passed": 172}, "deselected": 0, "failures": [], "skips": {}}
assert re.search(r"(?m)^collecting .* collected 172 items$", raw)
assert re.search(r"(?m)^=+ 172 passed in [0-9.]+s =+$", raw)
observed_ids = re.findall(r"(?m)^(tests/\S+) PASSED \[\s*\d+%\]$", raw)
assert len(observed_ids) == len(set(observed_ids)) == 172
observed_counts = dict(Counter(name.split("::")[0] for name in observed_ids))
assert observed_counts == {
    "tests/unit/ctl/test_native_quality_producer.py": 69,
    "tests/unit/marketdata/test_native_quality_inputs.py": 7,
    "tests/unit/ctl/test_native_quality_operation_binding.py": 16,
    "tests/unit/marketdata/test_static_rules.py": 77,
    "tests/architecture/test_import_contracts.py": 1,
    "tests/architecture/test_tripwires.py": 2,
}
assert all(name in observed_ids for name in selectors[4:])
assert "tests/unit/marketdata/test_static_rules.py::test_a_module_imports_only_the_standard_library_pydantic_and_the_layers_below[publisher]" in observed_ids
assert "tests/unit/marketdata/test_static_rules.py::test_the_hub_never_imports_the_adapters_the_ctl_or_the_registry" in observed_ids
assert "tests/unit/marketdata/test_static_rules.py::test_every_public_class_and_function_has_a_docstring" in observed_ids
install_command = "===== install: /opt/venv/bin/python -m pip install --isolated --no-index --no-deps --no-build-isolation --disable-pip-version-check --quiet -e /work"
assert install_command in raw
pytest_command = "===== pytest-B: /opt/venv/bin/python -m pytest -p scripts.linux_gate --linux-gate-report /scratch/report-pytest-B.json --basetemp=/scratch/basetemp --continue-on-collection-errors -o verbosity_assertions=2 -q --tb=line -vv " + " ".join(selectors)
assert [line for line in raw.splitlines() if line.startswith("===== pytest-B:")] == [pytest_command]
host_stdout = HERE / "native-focused-host.stdout.txt"
host_stderr = HERE / "native-focused-host.stderr.txt"
assert host_stderr.read_bytes() == b"" and raw_bytes in host_stdout.read_bytes()
assert host_stdout.read_bytes().endswith(b"GREEN R11-DOWNWARD-NATIVE-FOCUSED: pytest-B\r\n")
driver = HERE / "adopt_and_run_parallel_root.py"
assert sha(driver) == "bd1349e0f2fc1bdf5d47b4967b5154ca74fde19a2529bcbef4bc1f0efb603189"
prior_red = HERE.parent / "native-quality-producer-v1/whole-independent-completed-RED-audit-r11-v3.json"
assert sha(prior_red) == "5b71be3793505d54e403a3674be485f182ad27cbc336cced78b0c611fc47c54b"
assert read(prior_red)["acceptance_eligible"] is False
stable()
out = {
    "status": "ACTUAL_NATIVE_DOWNWARD_BINDING_NORMAL_LINUX_B_172_PASS_INDEPENDENT_ARTIFACT_AUDIT",
    "reviewer": "/root/r11_feasibility", "native172_pass": True, "actual15_adoption_exact": True,
    "source980_SAME2_inventory981_hashonly_head_status_exact_before_after": True,
    "head_origin": head, "adoption_sha256": sha(adoption_path), "claim_sha256": sha(claim_path), "host_receipt_sha256": sha(host_path), "joint_receipt_sha256": sha(joint_path),
    "native6": native6, "source_static_preparation_peer_sha256": sha(native_peer_path), "other_disjoint_funding9_pins_exact": True,
    "observed": {"total_passed": 172, "collected": 172, "successful_unique_node_ids": 172, "per_module_counts": observed_counts, "snapshot_files": 981, "snapshot_skipped": 0, "failures": 0, "errors": 0, "skips": 0, "deselected": 0, "python": record["python"], "machine": record["machine"], "leg": "B", "pytest_step_seconds": record["steps"]["pytest-B"]["seconds"], "host_seconds": host["seconds"]},
    "passed_node_ids": observed_ids, "normal_CLI": host["command"], "normal_pytest_command": pytest_command,
    "config_conftest_and_gate_pins": {name: pins[name] for name in ("pyproject.toml", "tests/conftest.py", "scripts/linux_gate.py")},
    "raw_pins": {"pytest-B.log": sha(raw_path), "summary.json": sha(summary_path), "native-focused-host.stdout.txt": sha(host_stdout), "native-focused-host.stderr.txt": sha(host_stderr)},
    "original_new_four_architecture_failures_now_covered_and_passed_in_focused_epoch": True,
    "adopter_review": "Read full root adopter/parallel driver. Candidate15/preimages checked before writes, backed-up11 existing originals exact, four newly absent paths created exclusively, all actual980 bytes and source inventory981/SAME2/head/status exact before and after completed suite; same output bytes equal prior independent source/static candidates. No product file changed by reviewer.",
    "shared_full_source_scanner_scope": "The original full-tree import-contract, HYG and scope tests ran once within this native suite over the actual15 source snapshot; this is focused scanner coverage of all980, not a combined whole gate.",
    "joint_other_suite_disposition": "Funding terminal exit1 is retained as RED. This report does not inspect/reclassify its raw failures; root and separate funding peer own its independent RED closure. Both-focused or component acceptance is false.",
    "prior_native_quality_whole_RED_sha256_retained": sha(prior_red),
    "both_focused_acceptance": False, "component_acceptance": False, "whole_or_full_R11_acceptance": False,
    "no_rerun_or_actual_mutation_by_reviewer": True, "ignored_config_content_inspected_or_displayed": False,
    "limits": "Actual native172 focused evidence only. The source/static checks are linked to identical actual6; no repeat statics executed here. Existing native temporal UTC/69/effective18P/compiler/ENTRY authority remains outside this slice. Full original whole RED cannot become GREEN without a later combined whole gate.",
    "findings": [], "auditor_sha256": sha(Path(__file__)),
}
target = HERE / "native172-independent-completed-peer-r11-v1.json"
assert not target.exists()
target.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": target.relative_to(ROOT).as_posix(), "sha256": sha(target), "native172_pass": True, "whole_or_full_R11_acceptance": False}))
