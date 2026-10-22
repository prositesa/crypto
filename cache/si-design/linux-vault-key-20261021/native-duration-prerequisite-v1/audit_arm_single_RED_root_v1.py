"""Close completed ARM9 raw artifacts; retain partial SCOPE as zero credit."""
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
packet_path = HERE / "arm-single-runtime-completed-author-packet-r11-v1.json"
assert sha(packet_path) == "04cca835caee230da830f97dcc318c30a8dcef8c6e324c442c681fe9b88f70cc"
packet = load(packet_path)
for key in ("artifacts", "external_basis", "reused_complete_A_NEW43_artifact_pins"):
    for name, digest in packet[key].items():
        assert sha(HERE / name) == digest, name
assert len(packet["artifacts"]) == 78 and len(packet["external_basis"]) == 11
epoch = HERE / packet["epoch"]
terminal_path = epoch / "terminal.json"
assert sha(terminal_path) == packet["terminal_sha256"] == "ab55644bd8ea1f63a46adcda245031220b471af61bba8ec8bfa8584b641a4139"
terminal = load(terminal_path)
assert terminal["status"] == "RED_STOPPED" and terminal["cache_slot_free_claim"]
assert terminal["all_started_owned_names_absent_confirmed"] and terminal["final_source_guard_exact"]
order = ["arm64-B-NEW43", "arm64-A-CLOCK", "arm64-B-CLOCK", "arm64-A-HYG", "arm64-B-HYG",
         "arm64-A-SUPPRESS", "arm64-B-SUPPRESS", "arm64-A-SCOPE"]
assert [row["directory"] for row in terminal["cohorts"]] == order
assert not (epoch / "arm64-B-SCOPE").exists()
pins = load(HERE / "runtime-source981-pins.json")
assert len(pins) == 981
assert {p.relative_to(HERE / "runtime-source").as_posix(): sha(p)
        for p in (HERE / "runtime-source").rglob("*") if p.is_file()} == pins


def inspect(directory, expected_count, is_scope=False):
    receipt = load(directory / "receipt.json")
    raw = (directory / "stdout.txt").read_bytes()
    assert receipt["stdout_sha256"] == sha(directory / "stdout.txt")
    assert receipt["stderr_sha256"] == sha(directory / "stderr.txt")
    cleanup = load(directory / "owned-container-cleanup.json")
    assert sha(directory / "owned-container-cleanup.json") == receipt["owned_cleanup_sha256"]
    assert receipt["owned_absence_confirmed"] and cleanup["owned_absence_confirmed"]
    assert cleanup["query_exit"] == 0
    assert not (directory / "owned-container-query-stdout.txt").read_bytes().strip()
    assert receipt["private_source981_before_after_exact"] and receipt["actual_guard_before_after_exact"]
    assert receipt["image"] == "sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e"
    cmd = receipt["command"]
    for flag, value in (("--platform", "linux/arm64"), ("--network", "none"), ("--user", "1000:1000"),
                        ("--memory", "512m"), ("--cap-drop", "ALL"), ("--security-opt", "no-new-privileges")):
        assert cmd[cmd.index(flag) + 1] == value
    assert "--read-only" in cmd and "--rm" in cmd
    vv = [value.decode() for value in re.findall(
        rb"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$", raw, re.M)]
    assert vv == receipt["successful_unique_vv_nodeids"]
    if is_scope:
        assert receipt["exit"] == 124 and receipt["timed_out"] and receipt["seconds"] >= 300
        assert vv == ["tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src"]
        assert receipt["proof"] is None and receipt["xml_nodeids"] == []
        assert not (directory / "proof.json").exists() and not (directory / "report.xml").exists()
        assert b"DURATION_ARM_COHORT_RESULT " not in raw
        assert cleanup["kill_exit"] == 0
        return []
    assert receipt["exit"] == 0 and receipt["status"] == "GREEN_SELECTED_COHORT_ONLY"
    assert not receipt["timed_out"] and receipt["metadata_errors"] == []
    proof = load(directory / "proof.json")
    assert proof == receipt["proof"]
    blocks = [json.loads(v.split(b" ", 1)[1]) for v in raw.splitlines()
              if v.startswith(b"DURATION_ARM_COHORT_RESULT ")]
    assert len(blocks) == 1
    assert base64.b64decode(blocks[0].pop("junit_raw_base64"), validate=True) == (directory / "report.xml").read_bytes()
    assert blocks[0] == proof and proof["junit_raw_sha256"] == sha(directory / "report.xml")
    assert len(vv) == len(set(vv)) == expected_count
    assert vv == proof["collected_unique_nodeids"] == receipt["xml_nodeids"]
    assert proof["pytest_exit"] == 0 and proof["collection_errors"] == proof["deselected"] == []
    assert proof["all_selected_passed_no_skips_errors"] and proof["source981_before_after_exact"]
    assert len(proof["reports"]) == expected_count * 3
    assert all(row["outcome"] == "passed" for row in proof["reports"])
    expected_phases = collections.Counter({(node, phase): 1 for node in vv for phase in ("setup", "call", "teardown")})
    assert collections.Counter((row["nodeid"], row["when"]) for row in proof["reports"]) == expected_phases
    cases = ET.fromstring((directory / "report.xml").read_bytes()).findall(".//testcase")
    assert len(cases) == expected_count and not any(list(case) for case in cases)
    assert collections.Counter(case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"] for case in cases) == collections.Counter(vv)
    assert proof["original_conftest_loaded_without_stub"] and proof["original_conftest_sha256"] == pins["tests/conftest.py"]
    assert proof["architecture"] == "arm64" and proof["machine"] == "aarch64"
    assert proof["python"].startswith("3.14.8") and proof["uid"] == proof["gid"] == 1000
    assert proof["security_status"] == {"CapEff": "0000000000000000", "NoNewPrivs": "1"}
    assert proof["hypothesis_profile"] == "gate" and proof["hypothesis_max_examples"] == 500
    assert proof["hypothesis_database"] is None and proof["hypothesis_derandomized"]
    assert not proof["property_examples_claimed"] and not proof["old37_clock_cases_executed"]
    assert proof["network_interfaces"] == ["lo"]
    expected_locale, expected_utf8 = ("C", 0) if proof["leg"] == "A" else ("C.UTF-8", 1)
    assert proof["LC_ALL"] == expected_locale and proof["utf8_mode"] == expected_utf8
    assert not receipt["old_AMD_or_ARM45_partial_credit_donated"]
    return vv


reused = HERE / "arm-split-runtime/epoch-1792653792425973900/arm64-A-NEW43"
unions = {"A": inspect(reused, 43), "B": []}
fresh_completed = 0
for row in terminal["cohorts"]:
    directory = epoch / row["directory"]
    assert sha(directory / "receipt.json") == row["receipt_sha256"]
    is_scope = row["directory"].endswith("SCOPE")
    ids = inspect(directory, 43 if row["directory"].endswith("NEW43") else 1, is_scope)
    if not is_scope:
        leg = row["directory"].split("-")[1]
        assert not set(ids) & set(unions[leg])
        unions[leg].extend(ids)
        fresh_completed += len(ids)
assert fresh_completed == 49
assert len(unions["A"]) == len(set(unions["A"])) == len(unions["B"]) == len(set(unions["B"])) == 46
assert set(unions["A"]) == set(unions["B"])
guard = load(HERE / "arm-split-actual-guard-root-v3.json")
assert len(guard["actual_source_pins"]) == 981
assert all(sha(ROOT / name) == digest for name, digest in guard["actual_source_pins"].items())
assert all(sha(Path(name)) == digest for name, digest in guard["shared_memory_pins"].items())
git = lambda *args: subprocess.check_output(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args], cwd=ROOT).decode().strip()
assert git("rev-parse", "HEAD") == git("rev-parse", "origin/main") == guard["head"]
assert not git("status", "--porcelain")
out = HERE / "arm-single-runtime-RED-completed-root-v1.json"
assert not out.exists()
report = {
    "status": "ROOT_ARM_SINGLE_COMPLETED_RED_ARTIFACT_REVIEW_CLOSED",
    "author_packet_sha256": sha(packet_path), "terminal_sha256": sha(terminal_path),
    "all78_artifacts11_external9_reuse_pins_raw_exact": True,
    "fresh_completed_cohorts": 7, "fresh_completed_cases": fresh_completed,
    "completed_disjoint_unions": unions,
    "complete_cases_per_ARM_leg_from_distinct_cohorts": 46,
    "author_terminal_unions_empty_metadata_not_used_as_evidence": True,
    "A_SCOPE_timeout124_vv1_only_completion_credit": 0,
    "A_SCOPE_no_final_hook_XML_or_inner_private_after": True,
    "B_SCOPE_not_started": True,
    "all8_started_owned_names_absent_confirmed": True,
    "private981_actual_filtered981_distinct_epochs_and_SAME2_exact": True,
    "original_AMD47x2_retained_not_repeated": True,
    "old_partial45_GLOBAL4partial2_SCOPEpartial1_credit": 0,
    "single47_run_or_allfour_acceptance": False,
    "actual_policy_or_fullowner_acceptance": False,
    "cause": "UNPROVEN; A-SCOPE printed one PASSED call before timeout, but no full completion artifacts. No product assertion failure proved.",
    "next": "Independent execution peer closure before actual guard release. Preserve RED, no retry or300s increase; any source-only cost diagnosis is a new limited task."
}
out.write_bytes((json.dumps(report, indent=2) + "\n").encode())
print(json.dumps({"path": str(out), "sha256": sha(out), "fresh_completed_cases": fresh_completed,
                  "completed_cases_each_ARM_leg": 46, "scope_completion_credit": 0}))
