"""Close first B8 runtime RED from complete raw reports, not passing-vv alone."""
import base64
import collections
import hashlib
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
packet_path = HERE / "runtime-first-RED-completed-packet-linux-01a16039-v1.json"
assert sha(packet_path) == "29283db950a9cbe05ef5d8f55ebf42285919b7e63da4332b4ab1a24e1decec43"
packet = load(packet_path)
assert len(packet["artifacts"]) == 16 and len(packet["external_basis"]) == 12
for key in ("artifacts", "external_basis"):
    for name, digest in packet[key].items():
        assert sha(HERE / name) == digest, name
assert sha(HERE / packet["diagnosis_file"]) == packet["diagnosis_sha256"]
for folder, pins in (("source", packet["source29_pins"]), ("frozen-source-v1", packet["source29_pins"]),
                     ("runtime-source-v1", packet["runtime30_pins"])):
    directory = HERE / folder
    assert {p.relative_to(directory).as_posix(): sha(p) for p in directory.rglob("*") if p.is_file()} == pins
epoch = HERE / packet["epoch"]
assert sha(epoch / "terminal.json") == packet["terminal_sha256"] == "e3afe25445236a5954769c01c6f89f80a3ffa522cc466452afab4eaa9819b1d5"
terminal = load(epoch / "terminal.json")
assert terminal["status"] == "RED_STOPPED" and terminal["cache_slot_free_claim"]
assert terminal["all_owned_names_absent_confirmed"] and len(terminal["legs"]) == 1
assert not any((epoch / name).exists() for name in ("amd64-B", "arm64-A", "arm64-B"))
directory = epoch / "amd64-A"
receipt, proof = load(directory / "receipt.json"), load(directory / "proof.json")
assert receipt["exit"] == proof["pytest_exit"] == 1 and not receipt["timed_out"]
assert receipt["proof"] == proof and receipt["metadata_errors"] == ["AssertionError"]
assert receipt["stdout_sha256"] == sha(directory / "stdout.txt") and receipt["stderr_sha256"] == sha(directory / "stderr.txt")
raw = (directory / "stdout.txt").read_bytes()
blocks = [json.loads(line.split(b" ", 1)[1]) for line in raw.splitlines() if line.startswith(b"B8_OWNER_NEW_MODULE_RESULT ")]
assert len(blocks) == 1
assert base64.b64decode(blocks[0].pop("junit_raw_base64"), validate=True) == (directory / "report.xml").read_bytes()
assert blocks[0] == proof and proof["junit_raw_sha256"] == sha(directory / "report.xml")
ids = proof["collected_unique_nodeids"]
assert len(ids) == len(set(ids)) == 65
phases = proof["phase_reports"]
assert len(phases) == 195
assert collections.Counter((row["nodeid"], row["when"]) for row in phases) == collections.Counter({(node, phase): 1 for node in ids for phase in ("setup", "call", "teardown")})
failed = [row for row in phases if row["outcome"] != "passed"]
expected_failed = {"tests/unit/brain/test_prompt_binding.py::test_bad_template_context_is_not_silently_repaired_by_rendering[" + field + "]" for field in ("pack_sha256", "pack_ref")}
assert len(failed) == 2 and {row["nodeid"] for row in failed} == expected_failed
assert all(row["when"] == "call" and row["outcome"] == "failed" and "assert 'INPUT' == 'CONTEXT'" in row["longrepr"] for row in failed)
passed = [row["nodeid"] for row in phases if row["when"] == "call" and row["outcome"] == "passed"]
vv = [v.decode() for v in re.findall(rb"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$", raw, re.M)]
assert len(passed) == 63 and vv == passed == receipt["successful_unique_vv_nodeids"]
cases = ET.fromstring((directory / "report.xml").read_bytes()).findall(".//testcase")
xml_ids = [node.attrib["classname"].replace(".", "/") + ".py::" + node.attrib["name"] for node in cases]
assert xml_ids == ids == receipt["xml_nodeids"]
assert len(cases) == 65 and sum(len(node.findall("failure")) for node in cases) == 2
assert not any(node.findall("error") or node.findall("skipped") for node in cases)
assert proof["collection_errors"] == proof["deselected"] == []
assert proof["observed_module_case_counts"] == {"tests/unit/brain/test_prompt_binding.py": 21, "tests/unit/brain/test_output_check_owner.py": 44}
assert proof["source30_before_after_exact"] and proof["original_full_conftest_without_stub"]
assert proof["original_conftest_sha256"] == sha(ROOT / "tests/conftest.py")
assert proof["machine"] == "x86_64" and proof["python"].startswith("3.14.8")
assert proof["uid"] == proof["gid"] == 1000 and proof["network_interfaces"] == ["lo"]
cleanup = load(directory / "owned-container-cleanup.json")
assert sha(directory / "owned-container-cleanup.json") == receipt["owned_cleanup_sha256"]
assert cleanup["owned_absence_confirmed"] and cleanup["query_exit"] == 0
assert not (directory / "owned-container-query-stdout.txt").read_bytes().strip()
assert receipt["private_source30_before_after_exact"] and receipt["actual_guard_before_after_exact"]
guard = load(HERE / "actual-guard-root-v1.json")
assert len(guard["actual_source_pins"]) == 981 and all(sha(ROOT / name) == digest for name, digest in guard["actual_source_pins"].items())
assert all(sha(Path(name)) == digest for name, digest in guard["shared_memory_pins"].items())
git = lambda *args: subprocess.check_output(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args], cwd=ROOT).decode().strip()
assert git("rev-parse", "HEAD") == git("rev-parse", "origin/main") == guard["head"] and not git("status", "--porcelain")
out = HERE / "runtime-first-RED-completed-root-review-v1.json"
assert not out.exists()
report = {"status": "ROOT_FIRST_B8_RUNTIME_COMPLETED_RED_ARTIFACT_REVIEW_CLOSED",
    "packet_sha256": sha(packet_path), "terminal_sha256": sha(epoch / "terminal.json"),
    "all16_artifacts12_basis_source29_frozen29_runtime30_exact": True,
    "actual981_SAME2_HEAD_origin_clean_exact": True,
    "AMD_A_collected": 65, "AMD_A_call_passed": 63, "AMD_A_call_failed": 2,
    "all195_phases_full_reported": True, "setup65_teardown65_all_passed": True,
    "vv_hook_XML_and_failure_ids_exact": True,
    "failed_ids": sorted(expected_failed), "passed_ids": passed,
    "failure_fingerprints": {row["nodeid"]: hashlib.sha256(row["longrepr"].encode()).hexdigest() for row in failed},
    "source_diagnosis": "Original B1 BrainCallRequest._consistent checks pack_ref_of(pack_sha256); each unchecked single-field donation creates an invalid pair. Strict request snapshot rejects INPUT before the canonical context. Original tests expected CONTEXT with an unmet B1-valid precondition. No silent repair proved.",
    "failed_case_later_assertion_or_privacy_credit": 0,
    "host_XML_failure_element_rejection_is_not_missing_infrastructure_proof": True,
    "remaining_three_legs_not_run": True, "owned_name_absent_and_slot_free": True,
    "all65_fourlegs_or_actual_B8_package_acceptance": False,
    "automatic_fix_or_retry_granted": False,
    "next": "Different execution peer closure; then exact NEWtest-only correction: preserve invalid-pair INPUT coverage and add a genuinely B1-valid wrong-pair CONTEXT oracle. Paired source review and fresh bounded runtime release required."}
out.write_bytes((json.dumps(report, indent=2) + "\n").encode())
print(json.dumps({"path": str(out), "sha256": sha(out), "passed": 63, "failed": 2, "guard_closed_root_only": True}))
