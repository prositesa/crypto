"""Independent completed actual NEW5/139 normal-CLI artifact audit; no reruns."""

import ast
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
RUN = ROOT / ".cache/linux-gate/R11-CANONICAL-GROUNDING-CONTEXT139/run-0001"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def git(*args):
    return subprocess.check_output(["git", "-c", "core.fsmonitor=false", *args], cwd=ROOT).decode().strip()


host_path = HERE / "actual139-host-result.json"
assert sha(host_path) == "6721a061836d7b3329bf3382c7746b50c447fe18f3c1918e42a3bdbca3b2f177"
host = read(host_path)
assert host["exit"] == 0 and host["raw_audits_required"]
assert host["all976_SAME2_inventory977_head_status_exact"]
assert host["whole_component_or_full_R11_acceptance"] is False
adoption_path = HERE / "actual5-adoption.json"
assert sha(adoption_path) == host["adoption_sha256"] == "7a4cc9c0f7c169a891441cf7f16470b68cf2eafd075b8b1774162c948644af01"
adoption = read(adoption_path)
claim_path = HERE / "actual5-claim.json"
assert sha(claim_path) == adoption["claim_sha256"] == "627fb5bc2fa1ea2c2098dab2b060f4f2188a768d05ba90c96f5536f70c469e0f"
claim = read(claim_path)
head = adoption["published_claim_head"]
assert head == "982023ed12d2c4bc6f0b97dc47168ee4fc32b6ce"
pins = adoption["actual_expected976_pins"]
assert len(pins) == 976 and len(claim["preclaim_tracked971_pins"]) == 971
assert set(claim["candidate5"]) == set(adoption["adopted_paths"]) and len(adoption["adopted_paths"]) == 5
assert set(pins) == set(claim["preclaim_tracked971_pins"]) | set(claim["candidate5"])
assert adoption["shared_memory_pins"] == claim["postclaim_shared_memory_pins"] and len(adoption["shared_memory_pins"]) == 2
assert pins["docs/HANDOFF.md"] == claim["handoff_sha256"]
assert all(pins[name] == digest for name, digest in claim["preclaim_tracked971_pins"].items() if name != "docs/HANDOFF.md")
inventory_path = ROOT / ".cache/p4-impl/R11/resume-20261019/native-configured-binding-v1/observe_whole_freeze_v1.py"
assert sha(inventory_path) == "e8f7f1071444916de33f7ce55385b8cd4d8aee08d58003f7d21cf2b090834a9e"
inventory = runpy.run_path(str(inventory_path), run_name="metadata_inventory_only")["inventory"]
extra = adoption["ignored_extra_file_pins_hash_only_no_config_content"]
assert set(extra) == {".claude/settings.local.json"} and adoption["snapshot_expected_files"] == 977


def stable():
    assert all(sha(ROOT / name) == expected for name, expected in pins.items())
    assert all(sha(Path(name)) == expected for name, expected in adoption["shared_memory_pins"].items())
    assert all(sha(ROOT / name) == expected for name, expected in extra.items())
    assert inventory() == set(pins) | set(extra)
    assert set(git("ls-files").splitlines()) == set(claim["preclaim_tracked971_pins"])
    assert git("rev-parse", "HEAD") == git("rev-parse", "origin/main") == head
    assert git("status", "--porcelain") == adoption["status_porcelain"]


stable()
packet_path = HERE / "packet.json"
assert sha(packet_path) == "ceb56b9db2a48224cd46bbb17f88032ffda5c9f9586ea143c4cd2749ab7a0ffe"
packet = read(packet_path)
candidate5 = {row["path"]: row["sha256"] for row in packet["candidate5_for_future_root_claim"]}
assert candidate5 == claim["candidate5"] == {name: pins[name] for name in candidate5}
assert all(sha(HERE / "source" / name) == expected for name, expected in candidate5.items())
prep_path = HERE / "completed-preparation-independent-peer-r11-v1.json"
assert sha(prep_path) == "085872a9399a88dadf2e5722db747865e709d5be4832d37ac1cefddf3583406b"
prep = read(prep_path)
assert prep["candidate5"] == candidate5 and prep["all_original_test_functions"] == 46 and prep["all_original_assertions"] == 146
assert prep["production_import_only"]["tests_executed"] == 0 and not prep["actual_adoption"]
assert prep["statics"]["strict_mypy5"] == prep["statics"]["ruff_check"] == prep["statics"]["ruff_format_check"] == 0
for relative, origin in packet["base26_raw_exact"].items():
    assert pins[relative] == origin["sha256"] == sha(HERE / "source" / relative)
assert not (ROOT / "src/trader_harness/providers/dispatch.py").exists()
assert not (ROOT / "src/trader_harness/providers/grounding.py").exists()
assert not (ROOT / "src/trader_harness/providers/context.py").exists()
utility_path = ROOT / ".cache/p4-impl/R11/resume-20261019/minimum-feasibility-v1/audit_combined_full_01a16039.py"
assert sha(utility_path) == "58fb83307bca1b3b88114d7e4a06b097da2b22f26cf7ed24c658e6edd8ed3814"
utility = runpy.run_path(str(utility_path), run_name="AST_count_utilities_only")
count_cases, utc_ns = utility["count_cases"], utility["utc_ns"]
module_counts = {name: count_cases(ROOT / name) for name in ("tests/unit/brain/test_brain_grounding.py", "tests/unit/brain/test_brain_context.py")}
assert module_counts == {"tests/unit/brain/test_brain_grounding.py": (75, []), "tests/unit/brain/test_brain_context.py": (63, [])}
hygiene_node = "tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src"
tripwire_tree = ast.parse((ROOT / hygiene_node.split("::")[0]).read_bytes())
hygiene = next(node for node in tripwire_tree.body if isinstance(node, ast.FunctionDef) and node.name == hygiene_node.split("::")[1])
assert hygiene.decorator_list == []
expected_command = ["C:/Python314/python.exe", "-I", "scripts/linux_gate.py", "pytest", "--label", "R11-CANONICAL-GROUNDING-CONTEXT139", "--leg", "B", "--", "--tb=line", *module_counts, hygiene_node]
assert host["command"] == expected_command
summary_path = RUN / "summary.json"
summary = read(summary_path)
assert summary["label"] == "R11-CANONICAL-GROUNDING-CONTEXT139" and summary["head"] == head
assert summary["verdict"] == "GREEN" and summary["findings"] == []
raw_path = RUN / "pytest-B.log"
raw_bytes = raw_path.read_bytes()
raw = raw_bytes.decode("utf-8")
markers = [json.loads(line.removeprefix("LINUX-GATE-RESULT ")) for line in raw.splitlines() if line.startswith("LINUX-GATE-RESULT ")]
assert len(markers) == 1
record = markers[0]
assert {key: summary[key] for key in record} == record
assert record["python"] == "3.14.8" and record["machine"] == "x86_64"
assert set(record["steps"]) == {"snapshot", "install", "pytest-B"}
assert all(step["exit"] == 0 for step in record["steps"].values())
assert record["steps"]["snapshot"]["files"] == 977 and record["steps"]["snapshot"]["skipped"] == 0
assert '===== install: /opt/venv/bin/python -m pip install --isolated --no-index --no-deps --no-build-isolation --disable-pip-version-check --quiet -e /work' in raw
pytest_command = "===== pytest-B: /opt/venv/bin/python -m pytest -p scripts.linux_gate --linux-gate-report /scratch/report-pytest-B.json --basetemp=/scratch/basetemp --continue-on-collection-errors -o verbosity_assertions=2 -q --tb=line " + " ".join(expected_command[10:])
assert [line for line in raw.splitlines() if line.startswith("===== pytest-B:")] == [pytest_command]
report = record["steps"]["pytest-B"]["report"]
assert report == {"exit_status": 0, "outcomes": {"passed": 139}, "deselected": 0, "failures": [], "skips": {}}
assert re.search(r"(?m)^139 passed in [0-9.]+s$", raw)
assert not any(key in report for key in ("collected_ids", "successful_ids", "passed_ids"))
host_stdout = HERE / "actual139-host.stdout.txt"
host_stderr = HERE / "actual139-host.stderr.txt"
assert host_stderr.read_bytes() == b""
assert raw_bytes in host_stdout.read_bytes()
assert host_stdout.read_bytes().endswith(b"GREEN R11-CANONICAL-GROUNDING-CONTEXT139: pytest-B\r\n")
assert utc_ns(record["started_utc"]) > adoption_path.stat().st_mtime_ns
native_red = ROOT / ".cache/p4-impl/R11/resume-20261019/native-quality-producer-v1/whole-independent-completed-RED-audit-r11-v3.json"
assert sha(native_red) == "5b71be3793505d54e403a3674be485f182ad27cbc336cced78b0c611fc47c54b"
assert read(native_red)["gate_verdict"] == "RED" and read(native_red)["acceptance_eligible"] is False
stable()
out = {
    "status": "ACTUAL_NEW5_FULL_MODULES_PLUS_HYG_ONE_NORMAL_LINUX_B_139_PASS_INDEPENDENT_ARTIFACT_AUDIT",
    "reviewer": "/root/r11_feasibility", "actual139_pass": True, "actual5_adoption_exact": True,
    "head_origin": head, "source976_SAME2_inventory977_hashonly_head_status_exact_before_after": True,
    "adoption_sha256": sha(adoption_path), "claim_sha256": sha(claim_path), "host_receipt_sha256": sha(host_path),
    "candidate5": candidate5, "new5_preparation_peer_sha256": sha(prep_path),
    "config_conftest_and_gate_pins": {name: pins[name] for name in ("pyproject.toml", "tests/conftest.py", "scripts/linux_gate.py")},
    "normal_CLI_selectors": expected_command, "raw_normal_pytest_command": pytest_command,
    "observed": {"total_passed": 139, "failures": 0, "errors": 0, "skips": 0, "deselected": 0, "snapshot_files": 977, "snapshot_skipped": 0, "python": "3.14.8", "machine": "x86_64", "leg": "B", "pytest_seconds": record["steps"]["pytest-B"]["seconds"], "host_seconds": host["seconds"]},
    "module_count_boundary": {"successful_ID_or_per_module_report_not_recorded": True, "AST_parameterization_forecast": module_counts, "unparameterized_HYG_selector_cases": 1, "full_two_module_sum_observed_with_HYG_one": 138, "explanation": "The normal CLI raw observes139 total with exactly the two full module selectors plus one unparameterized HYG test and0deselect/skip. Static current-module parameterization forecasts75/63; these are not independently observed successful IDs or per-module runtime counts. No collect/rerun was done to manufacture that evidence."},
    "raw_pins": {"pytest-B.log": sha(raw_path), "summary.json": sha(summary_path)},
    "host_raw_pins": {"actual139-host.stdout.txt": sha(host_stdout), "actual139-host.stderr.txt": sha(host_stderr)},
    "source_AST_inverse_46_functions_146_asserts": "Own prior NEW5 preparation peer is bound to the identical final five actual source/test bytes; original AST/assertions preserved, no new AST rewrite here.",
    "adopter_review": "Read complete combined adopter/runner. It checks all candidate5 absent and source hashes before exclusive creation; actual expected976 hashes and same2/inventory977 before/after actual normal CLI prove the completed exact output. No old file overwritten. This is completed-byte evidence, not general concurrency hardening of this helper.",
    "no_rerun_or_actual_mutation_by_reviewer": True, "ignored_config_content_inspected_or_displayed": False,
    "native_quality_whole_RED_sha256_retained": sha(native_red),
    "whole_component_or_full_R11_acceptance": False, "whole_or_full_R11_acceptance": False,
    "limits": "Focused139 only. No B6/B7/B8 runtime assembly, model/account calls, READY/STRONG/time/currentness/journal/risk/ENTRY authority. Native-quality whole remains RED until independently repaired and a later whole gate closes.",
    "findings": [], "auditor_sha256": sha(Path(__file__))
}
target = HERE / "actual139-independent-completed-peer-r11-v2.json"
assert not target.exists()
target.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": target.relative_to(ROOT).as_posix(), "sha256": sha(target), "actual139_pass": True, "whole_component_or_full_R11_acceptance": False}))
