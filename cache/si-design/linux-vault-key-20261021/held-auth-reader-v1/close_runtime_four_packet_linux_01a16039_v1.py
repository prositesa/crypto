"""Terminal-only stdlib audit/closure; query absence of the four owned names only."""

import base64
import hashlib
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent
RUN = BASE / "focused-runtime/epoch-1792651930236106800"
PACKET_PATH = BASE / "runtime-four-completed-packet-linux-01a16039-v1.json"
EVIDENCE_PATH = BASE / "runtime-four-evidence-pins-linux-01a16039-v1.json"
assert not PACKET_PATH.exists() and not EVIDENCE_PATH.exists()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def write_json(path, value):
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=True) + "\n").encode("utf-8"))


def file_pins(root):
    return {p.relative_to(root).as_posix(): sha(p) for p in sorted(root.rglob("*")) if p.is_file()}


expected = load(BASE / "source22-pins.json")
plan = load(BASE / "runtime-plan-linux-01a16039-v1.json")
release = load(BASE / "runtime-root-release-four-v1.json")
terminal = load(RUN / "terminal.json")
assert sha(RUN / "terminal.json") == "d79c030eb92e6ae74c82d4de6e4a8c28ff12dea7bf77e0874309c98b4eea84d8"
assert sha(BASE / "runtime-root-release-four-v1.json") == "02788196bf874cbeaa9b4bc7a549c14182da0a15a942624e286eebbd1afa797d"
assert terminal["status"] == "FOUR_FRESH_98_GREEN"
assert terminal["source22_pins"] == expected and len(expected) == 22
assert [row["leg"] for row in terminal["legs"]] == plan["leg_order"]
assert len(terminal["legs"]) == 4
assert terminal["root_release_sha256"] == sha(BASE / "runtime-root-release-four-v1.json")
assert terminal["plan_sha256"] == sha(BASE / "runtime-plan-linux-01a16039-v1.json")
for dirname in ("source", "frozen-source22", "runtime-source22"):
    assert file_pins(BASE / dirname) == expected
assert file_pins(RUN / "source22") == expected
assert sha(RUN / "control/run_inner.py") == plan["inner_sha256"]
assert sha(RUN / "control/pytest.ini") == plan["pytest_ini_sha256"]
assert load(RUN / "control/source22-pins.json") == expected

absence_rows = []
absence_dir = RUN / "owned-container-absence"
absence_dir.mkdir()
for leg_id in plan["leg_order"]:
    command = load(RUN / leg_id / "start.json")["command"]
    name = command[command.index("--name") + 1]
    assert name.startswith("held-auth98-" + leg_id.lower() + "-")
    query = ["docker", "ps", "-a", "--filter", "name=^/" + name + "$", "--format", "{{.ID}} {{.Names}}"]
    result = subprocess.run(query, capture_output=True, timeout=30, check=False)
    (absence_dir / (leg_id + ".stdout.txt")).write_bytes(result.stdout)
    (absence_dir / (leg_id + ".stderr.txt")).write_bytes(result.stderr)
    absence_rows.append({"leg": leg_id, "owned_name": name, "read_only_query": query,
        "exit": result.returncode, "absent": result.returncode == 0 and result.stdout.strip() == b"",
        "stdout_sha256": sha(absence_dir / (leg_id + ".stdout.txt")),
        "stderr_sha256": sha(absence_dir / (leg_id + ".stderr.txt"))})
write_json(absence_dir / "receipt.json", {"status": "OWNED_FOUR_ABSENT" if all(row["absent"] for row in absence_rows) else "ABSENCE_NOT_CONFIRMED",
    "terminal_sha256": sha(RUN / "terminal.json"), "queries": absence_rows,
    "no_new_container_started_or_external_container_modified": True})
assert all(row["absent"] for row in absence_rows)

rows = []
for terminal_row in terminal["legs"]:
    leg_id = terminal_row["leg"]
    directory = RUN / leg_id
    receipt = load(directory / "receipt.json")
    assert sha(directory / "receipt.json") == terminal_row["receipt_sha256"]
    assert receipt["status"] == "GREEN_98_NEW28_AFFECTED_READER70" and receipt["exit"] == 0
    assert receipt["timed_out"] is False and receipt["metadata_errors"] == []
    assert receipt["source22_pins"] == expected and receipt["host_source22_before_after_exact"] is True
    assert receipt["root_release_sha256"] == sha(BASE / "runtime-root-release-four-v1.json")
    assert receipt["plan_sha256"] == sha(BASE / "runtime-plan-linux-01a16039-v1.json")
    assert receipt["unchanged_kernel53_other_foundations_or_causal_executed"] is False
    for stream in ("stdout", "stderr"):
        assert sha(directory / (stream + ".txt")) == receipt[stream + "_sha256"]
    stdout = (directory / "stdout.txt").read_bytes()
    assert (directory / "stderr.txt").read_bytes() == b""
    markers = [json.loads(line.removeprefix(b"HELD_AUTH_RUNTIME_RESULT ")) for line in stdout.splitlines()
               if line.startswith(b"HELD_AUTH_RUNTIME_RESULT ")]
    env_markers = [json.loads(line.removeprefix(b"HELD_AUTH_RUNTIME_ENV ")) for line in stdout.splitlines()
               if line.startswith(b"HELD_AUTH_RUNTIME_ENV ")]
    assert len(markers) == len(env_markers) == 1
    full = markers[0]
    proof = {key: value for key, value in full.items() if key != "junit_raw_base64"}
    assert proof == receipt["proof"] == load(directory / "proof.json")
    assert all(proof[key] == value for key, value in env_markers[0].items())
    assert base64.b64decode(full["junit_raw_base64"], validate=True) == (directory / "report.xml").read_bytes()
    assert sha(directory / "report.xml") == proof["junit_raw_sha256"]
    xml = ET.parse(directory / "report.xml").getroot()
    xml_ids = [case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"] for case in xml.iter("testcase")]
    assert not any(list(xml.iter(tag)) for tag in ("failure", "error", "skipped"))
    vv_ids = [m.group(1).decode("utf-8") for m in re.finditer(
        rb"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$", stdout, re.MULTILINE)]
    assert len(vv_ids) == len(set(vv_ids)) == 98
    assert vv_ids == xml_ids == proof["collected_unique_nodeids"] == receipt["successful_unique_vv_nodeids"] == receipt["xml_nodeids"]
    assert re.search(rb"\b98 passed\b", stdout)
    assert proof["all98_passed_no_skips_errors_deselections"] is True and proof["pytest_exit"] == 0
    assert proof["collection_errors"] == proof["deselected_nodeids"] == proof["unexpected_product_or_kernel_modules"] == []
    assert proof["cases_by_file"] == {"tests/safebox/vault/test_held_index_auth.py": 28, "tests/safebox/vault/test_file_vault_read.py": 70}
    assert len(proof["families"]) == 39
    assert proof["reports"] == [{"nodeid": node, "when": phase, "outcome": "passed"}
        for node in vv_ids for phase in ("setup", "call", "teardown")]
    assert len(proof["reports"]) == 294
    assert all(proof[key] == expected for key in ("source22_private_before", "source22_ro_before", "source22_private_after", "source22_ro_after"))
    architecture, leg = leg_id.split("-")
    assert proof["python"].startswith("3.14.8 ") and proof["architecture"] == architecture and proof["leg"] == leg
    assert proof["machine"] == {"amd64": "x86_64", "arm64": "aarch64"}[architecture]
    assert proof["uid"] == proof["gid"] == 1000 and proof["HOME"] == "/home/tester"
    assert proof["LC_ALL"] == ("C" if leg == "A" else "C.UTF-8")
    assert proof["PYTHONUTF8"] == ("0" if leg == "A" else "1") and proof["utf8_mode"] == (0 if leg == "A" else 1)
    assert leg != "B" or proof["TZ"] == "UTC"
    assert proof["network_interfaces"] == ["lo"]
    assert proof["security_status"] == {"CapEff": "0000000000000000", "NoNewPrivs": "1"}
    assert proof["vault_test_mode"] == "0o700"
    command = receipt["command"]
    assert command == load(directory / "start.json")["command"]
    assert command[command.index("--network") + 1] == "none" and "--read-only" in command
    assert command[command.index("--user") + 1] == "1000:1000" and "no-new-privileges" in command
    assert command[command.index("--cap-drop") + 1] == "ALL" and "--pull=never" in command
    assert receipt["image"] == plan["images"][architecture] and receipt["image"] in command
    mounts = [command[i+1] for i, item in enumerate(command) if item == "--mount"]
    assert len(mounts) == 2 and all(m.endswith(",readonly") and str(RUN) in m for m in mounts)
    assert proof["pytest_command"][-2:] == plan["module_selectors"]
    assert "--rootdir=/tmp/source" in proof["pytest_command"] and "--confcutdir=/tmp/source/tests/safebox/vault" in proof["pytest_command"]
    rows.append({"leg": leg_id, "receipt_path": (directory / "receipt.json").relative_to(BASE).as_posix(),
        "receipt_sha256": sha(directory / "receipt.json"), "exit": 0, "seconds": receipt["seconds"],
        "observed_cases": 98, "observed_NEW_held_auth": 28, "observed_affected_original_reader": 70,
        "unique_families": 39, "successful_setup_call_teardown_reports": 294,
        "failures": 0, "errors": 0, "skips": 0, "deselections": 0,
        "vv_hook_XML_ids_exact": True, "RO_and_private_source22_before_after_exact": True})

artifact_paths = set(p for p in RUN.rglob("*") if p.is_file())
for dirname in ("source", "frozen-source22", "runtime-source22"):
    artifact_paths.update(p for p in (BASE / dirname).rglob("*") if p.is_file())
for name in ("source22-pins.json", "baseline21-pins.json", "runtime-preparation-pins-linux-01a16039-v1.json",
    "runtime-plan-linux-01a16039-v1.json", "runtime_host_guarded_linux_01a16039_v1.py",
    "runtime_inner_linux_01a16039_v1.py", "runtime-pytest.ini", "runtime-root-release-four-v1.json",
    "runtime-harness-completed-root-review-v1.json", "source-static-preparation-packet-r11-v1.json",
    "source-static-completed-root-review-v1.json", "source-static-independent-peer-linux-01a16039-v2.json",
    Path(__file__).name):
    artifact_paths.add(BASE / name)
evidence = {p.relative_to(BASE).as_posix(): sha(p) for p in sorted(artifact_paths)}
write_json(EVIDENCE_PATH, evidence)
packet = {"kind": "AUTHOR_CACHE_HELD_AUTH_READER_COMPLETED_FOUR_FRESH_RUNTIME",
    "status": "FOUR_98_GREEN_ROOT_AND_DIFFERENT_PEER_RUNTIME_AUDITS_REQUIRED",
    "epoch": RUN.relative_to(BASE).as_posix(),
    "terminal": {"path": (RUN / "terminal.json").relative_to(BASE).as_posix(), "sha256": sha(RUN / "terminal.json")},
    "source_static_packet": plan["source_static_packet"],
    "root_source_static_review": plan["root_source_static_review"],
    "independent_source_static_review": plan["independent_source_static_review"],
    "harness_review": {"path": "runtime-harness-completed-root-review-v1.json", "sha256": sha(BASE / "runtime-harness-completed-root-review-v1.json")},
    "runtime_release": {"path": "runtime-root-release-four-v1.json", "sha256": sha(BASE / "runtime-root-release-four-v1.json")},
    "runtime_plan": {"path": "runtime-plan-linux-01a16039-v1.json", "sha256": sha(BASE / "runtime-plan-linux-01a16039-v1.json")},
    "evidence": {"path": EVIDENCE_PATH.name, "sha256": sha(EVIDENCE_PATH), "count": len(evidence)},
    "source22_pins": expected,
    "legs": rows,
    "owned_container_absence": {"path": (absence_dir / "receipt.json").relative_to(BASE).as_posix(),
        "sha256": sha(absence_dir / "receipt.json"), "all_four_absent": True},
    "fresh_four_sequential_MAXONE": True,
    "unchanged_kernel53_other_foundations_or_causal_run": False,
    "reuse_scope": "Original reader70 is freshly rerun because _perform changed; new28 likewise fresh. Old baseline/kernel evidence is only referenced and is not transferred.",
    "limits": ["Private same held FD/auth facts only; no full transaction owner/flock/transform/nonce/duration/writer authority",
        "No latestness, rollback, malicious same-UID isolation, powerloss or actual SI3/mail acceptance",
        "No actual checkout/HF/SAME2/Git/sync/router/accounts/model/network changes"],
    "no_product_or_test_execution_by_closer": True,
    "closer": {"path": Path(__file__).name, "sha256": sha(Path(__file__))}}
write_json(PACKET_PATH, packet)
print(json.dumps({"packet": PACKET_PATH.name, "sha256": sha(PACKET_PATH), "evidence_count": len(evidence),
    "status": packet["status"], "owned_four_absent": True}))
