"""Close terminal evidence with stdlib only; never import/execute product or tests."""
import hashlib
import json
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIRST = HERE / "fresh-runtime/epoch-1792645637543712300"
REST = HERE / "fresh-runtime/epoch-1792645891559586200"
TARGET = "tests/safebox/vault/test_atomic_file_replace.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def pins(root):
    return {p.relative_to(root).as_posix(): sha(p) for p in sorted(root.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts}


def write(path, value):
    assert not path.exists(), path
    path.write_bytes((json.dumps(value, indent=2) + "\n").encode("utf-8"))


static_packet = HERE / "source-static-preparation-packet-01a16039.json"
assert sha(static_packet) == "2d145530d6f466c4dd586c46b9441f64be77ade9233ebf9ba0f89208ae21f4ca"
original = read(static_packet)
source_pins = original["source21_pins"]
assert len(source_pins) == 21
for root in (HERE / "source", HERE / "frozen-source21", FIRST / "source", REST / "source"):
    assert pins(root) == source_pins
base_pins = read(HERE / "base20-pins.json")
assert base_pins == original["base20_pins"]
assert pins(HERE.parent / "authenticated-reader-v1/source") == base_pins
scanner_pins = read(FIRST / "scanner13-pins.json")
assert len(scanner_pins) == 13
assert pins(HERE / "statics/run0007/scanners") == scanner_pins
assert read(REST / "scanner13-pins.json") == scanner_pins
assert read(REST / "source21-pins.json") == read(FIRST / "source21-pins.json") == source_pins
assert read(REST / "base20-pins.json") == read(FIRST / "base20-pins.json") == base_pins
first_terminal, rest_terminal = read(FIRST / "terminal.json"), read(REST / "terminal.json")
assert first_terminal["status"] == "RED_STOPPED" and len(first_terminal["legs"]) == 1
assert rest_terminal["status"] == "ALL_THREE_MISSING_GREEN_NEW_MODULE_ONLY"
assert len(rest_terminal["legs"]) == 3
assert [r["directory"] for r in rest_terminal["legs"]] == ["amd64-B", "arm64-A", "arm64-B"]
external = {
    "fresh-runtime-root-grant-01a16039-v1.json": "35f2f539b9164cb46297b20aef5a6c51bae57c18f3747bb3d402ffa4d2b2961d",
    "missing3-metadata-continuation-root-grant-01a16039-v1.json": "10a16eea7175f25ad96131ef92c172e27f007714fe8aae8d216b012eb207669c",
    "source-static-preparation-packet-01a16039.json": "2d145530d6f466c4dd586c46b9441f64be77ade9233ebf9ba0f89208ae21f4ca",
    "source-static-completed-root-review.json": "76340f2db65d219c9c818056fb017619677e0f1dda9e3342c771c1843bdbe061",
    "final-source-static-independent-peer-r11-v1.json": "54a56a69b079b2d7bc3e9c325ded85b46edeb510ae7e60117612e4832671a260",
    "fresh-runtime/epoch-1792645637543712300/root-terminal-metadata-audit.json": "a9e676b59060392408675b4919b685f42d6f7554092a7a2086afeeda2ef8cfaa",
    "fresh-runtime/epoch-1792645637543712300/metadata-diagnosis-independent-r11-v1.json": "65b6a4007b6ed435b81f02663e576758ea900bde67fda52d50d88bac4fd64c5c",
    "fresh-runtime/epoch-1792645637543712300/metadata-diagnosis-author-01a16039.json": "220ba09b1d30c582b12b0eebaeb7cf6a4c250c5dd60a25eb605250585a1eef97",
    "missing3-harness-preparation-proof-01a16039.json": "89c125f455b73f4c93b25a7bc1b95480cb47fd255ecb12647210d6316d7ee938",
}
for path, expected in external.items():
    assert sha(HERE / path) == expected, path
root_grant = read(HERE / "fresh-runtime-root-grant-01a16039-v1.json")
for epoch, host_name, snapshot_name in (
    (FIRST, "run_fresh_runtime_01a16039.py", "host_runner_epoch1.py"),
    (REST, "run_missing3_runtime_01a16039.py", "host_runner_missing3.py"),
):
    harness = read(epoch / "harness-pins.json")
    assert sha(HERE / host_name) == harness["host_runner"]
    if not (epoch / snapshot_name).exists():
        shutil.copyfile(HERE / host_name, epoch / snapshot_name)
    assert sha(epoch / snapshot_name) == harness["host_runner"]
    for path, expected in harness.items():
        if path != "host_runner":
            assert sha(epoch / path) == expected
inner_old = (FIRST / "control/run_inner.py").read_bytes()
inner_new = (REST / "control/run_inner.py").read_bytes()
anchor = b'command=["-c","/control/pytest.ini","--confcutdir="'
replacement = b'command=["--rootdir=/tmp/source","-c","/control/pytest.ini","--confcutdir="'
assert inner_old.count(anchor) == inner_new.count(replacement) == 1
assert inner_old.replace(anchor, replacement, 1) == inner_new
assert (FIRST / "control/pytest.ini").read_bytes() == (REST / "control/pytest.ini").read_bytes() == b"[pytest]\naddopts = --strict-markers\n"
rows, mapped_ids, container_names = [], [], []
for epoch, name in ((FIRST, "amd64-A"), (REST, "amd64-B"), (REST, "arm64-A"), (REST, "arm64-B")):
    out = epoch / name
    receipt, proof = read(out / "receipt.json"), read(out / "proof.json")
    assert receipt["proof"] == proof
    assert receipt["source21_pins"] == source_pins
    assert receipt["source_frozen_scanners_before_after_exact"]
    assert sha(out / "stdout.txt") == receipt["stdout_sha256"]
    assert sha(out / "stderr.txt") == receipt["stderr_sha256"]
    assert sha(out / "report.xml") == proof["junit_raw_sha256"]
    assert not (out / "stderr.txt").read_bytes()
    assert proof["pytest_exit"] == 0 and proof["collection_errors"] == []
    ids = proof["collected_unique_nodeids"]
    assert len(ids) == len(set(ids)) == 53 and len(proof["families"]) == 22
    assert len(proof["reports"]) == 159 and all(r["outcome"] == "passed" for r in proof["reports"])
    for phase in ("setup", "call", "teardown"):
        assert [r["nodeid"] for r in proof["reports"] if r["when"] == phase] == ids
    assert proof["unexpected_product_or_old_test_modules"] == []
    assert proof["source21_before_after_exact"]
    assert proof["uid"] == proof["gid"] == 1000 and proof["HOME"] == "/home/tester"
    assert proof["python"].startswith("3.14.8 ")
    assert proof["security_status"] == {"CapEff": "0000000000000000", "NoNewPrivs": "1"}
    assert proof["network_interfaces"] == ["lo"] and proof["vault_test_mode"] == "0o700"
    architecture, leg = name.split("-")
    assert proof["architecture"] == architecture and proof["leg"] == leg
    assert proof["machine"] == {"amd64": "x86_64", "arm64": "aarch64"}[architecture]
    assert proof["LC_ALL"] == ("C" if leg == "A" else "C.UTF-8")
    assert proof["PYTHONUTF8"] == str(proof["utf8_mode"]) == ("0" if leg == "A" else "1")
    assert leg != "B" or proof["TZ"] == "UTC"
    assert receipt["image"] == root_grant["image_" + architecture]
    command = receipt["command"]
    assert command[command.index("--network") + 1] == "none"
    assert command[command.index("--user") + 1] == "1000:1000"
    assert command[command.index("--platform") + 1] == "linux/" + architecture
    assert command[command.index("--cap-drop") + 1] == "ALL"
    assert command[command.index("--security-opt") + 1] == "no-new-privileges"
    assert "--read-only" in command and "--pull=never" in command
    assert sum(argument == "--mount" for argument in command) == 2
    assert command[command.index("--tmpfs") + 1] == "/tmp:rw,exec,mode=1777,size=268435456"
    assert "/vault-test:rw,noexec,mode=0700,uid=1000,gid=1000,size=16777216" in command
    container_names.append(command[command.index("--name") + 1])
    stdout = (out / "stdout.txt").read_bytes()
    if epoch == FIRST:
        assert receipt["exit"] == 92 and receipt["status"] == "RED_STOP_REMAINING_LEGS"
        assert not proof["all53_passed_no_skips_errors"]
        pattern = (rb"^\.\./\.\./control(?P<suffix>::test_\S+) <- "
            rb"\.\./tmp/source/tests/safebox/vault/test_atomic_file_replace\.py PASSED \[\s*\d+%\]$")
        observed = [m.group("suffix").decode("utf-8") for m in re.finditer(pattern, stdout, re.MULTILINE)]
        assert observed == ids
        canonical = [TARGET + node for node in ids]
        status = "ACTUAL_53_PASS_REUSED_THROUGH_CLOSED_ROOT_AND_PEER_METADATA_MAPPING; ORIGINAL_HARNESS92_RETAINED"
    else:
        assert receipt["exit"] == 0 and receipt["status"] == "GREEN_NEW53_ONLY"
        assert proof["all53_passed_no_skips_errors"]
        assert "--rootdir=/tmp/source" in proof["pytest_command"]
        assert receipt["successful_unique_vv_nodeids"] == ids
        canonical = ids
        status = "FRESH_53_PASS_NEW_HARNESS_EPOCH"
    assert all(node.startswith(TARGET + "::test_") for node in canonical)
    mapped_ids.append(canonical)
    suites = ET.fromstring((out / "report.xml").read_bytes()).findall("testsuite")
    assert len(suites) == 1
    suite = suites[0]
    assert {k: suite.attrib[k] for k in ("tests", "failures", "errors", "skipped")} == {
        "tests": "53", "failures": "0", "errors": "0", "skipped": "0"}
    cases = suite.findall("testcase")
    assert len(cases) == 53 and all(len(case) == 0 for case in cases)
    assert [case.attrib["name"] for case in cases] == [node.split("::", 1)[1] for node in ids]
    rows.append({"leg": name, "epoch": epoch.relative_to(HERE).as_posix(), "status": status,
        "receipt_sha256": sha(out / "receipt.json"), "proof_sha256": sha(out / "proof.json"),
        "stdout_sha256": sha(out / "stdout.txt"), "stderr_sha256": sha(out / "stderr.txt"),
        "raw_junit_sha256": sha(out / "report.xml"), "pytest_exit": 0,
        "original_harness_exit": receipt["exit"], "passed": 53, "families": 22,
        "failures_errors_skips": 0, "seconds": receipt["seconds"], "image": receipt["image"]})
assert len(set(container_names)) == 4
assert all(ids == mapped_ids[0] for ids in mapped_ids)
ids_path = HERE / "fresh-runtime-union-nodeids-01a16039.json"
write(ids_path, {"module": TARGET, "unique_ids_each_leg": mapped_ids[0],
                 "count_each_leg": 53, "families_each_leg": 22,
                 "AMD_A_mapping": "Rootless suffix -> exact arrow-linked NEWmodule, explicitly closed root+peer; not a claim original harness returned0."})
evidence = {}
for epoch in (FIRST, REST):
    evidence.update({p.relative_to(HERE).as_posix(): sha(p) for p in sorted(epoch.rglob("*")) if p.is_file()})
for path in ("run_fresh_runtime_01a16039.py", "run_missing3_runtime_01a16039.py",
             "diagnose_runtime_metadata_epoch1_01a16039.py", "prepare_missing3_harness_01a16039.py",
             "close_fresh_runtime_union_01a16039.py", "missing3-harness-only.diff",
             "fresh-runtime-union-nodeids-01a16039.json", *external):
    evidence[path] = sha(HERE / path)
evidence_path = HERE / "fresh-runtime-union-evidence-pins-01a16039.json"
write(evidence_path, evidence)
packet = {
    "status": "COMPLETED_DISTINCT_EPOCH_FOUR_LEG_OBSERVED_NEW_MODULE_ONLY_AWAITING_ROOT_AND_PEER_AUDITS",
    "source21_pins": source_pins, "base20_pins": base_pins, "scanner13_pins": scanner_pins,
    "source_static_packet_sha256": sha(static_packet), "external_closed_pins": external,
    "evidence": {"path": evidence_path.name, "sha256": sha(evidence_path), "entries": len(evidence)},
    "nodeids": {"path": ids_path.name, "sha256": sha(ids_path)},
    "observed_legs": rows,
    "observed_total_case_executions": 212,
    "same_unique_cases_each_leg": 53,
    "same_families_each_leg": 22,
    "successful_final_source_tests_before_runtime": 0,
    "original_failure_history": "Initial fullAMD-A pytest0/53PASS but author harness92 due rootdir/control prefix checks; untouched raw/receipt/terminal retain RED. Closed author/root/independent raw correspondences authorize reuse without rerun. Missing3 only used separate --rootdir=/tmp/source metadata epoch. There is no single new four-leg GREEN epoch.",
    "harness_delta": "Exact inner reverse bytes proof: only explicit --rootdir=/tmp/source. Host excludes AMD-A and updates three-leg bookkeeping; source/tests/INI/image/security/locale/proof checks unchanged.",
    "isolation": "Four fresh immutable containers sequential MAXONE; no network/caps/privileges, uidgid1000/defaultHOMEtester, ROsource21/privatecopy/tmpfs0700vault-test/scratch. Synthetic public authenticated empty-index vectors only.",
    "raw_hash_semantics": "Actual subprocess and JUnit bytes saved write_bytes, SHA256 without text normalization.",
    "source_old_closure_and_scanners_before_after_exact": True,
    "old_reader70_composition133_or_older_suites_executed": False,
    "causal10_plan_executed_or_authorized": False,
    "causal_plan": {"path": "fresh-verification-plan-01a16039.json", "sha256": sha(HERE / "fresh-verification-plan-01a16039.json")},
    "scope": "Private mechanics conditional on trusted futureowner authenticating complete files and retaining borrowedFD/cooperative flock graph. Attempted/returned/barrier facts remain distinct from cleanup/durability; possible_orphan never confers name ownership and false never proves no leftover.",
    "not_proven": ["publicwriter/fullowner/lock5s", "lostupdate/generation/nonce/time authority", "latest/antirollback", "arbitrary sameUID/root races or unconditional noleak", "media/powerloss durability", "create/backup/restore/rotation/serviceOPEN/mail", "actualSI3/R11 phase acceptance"],
    "next": "Root and independent completed audits; causal10 remains gated by separate later release. Do not rerun baseline or old suites.",
    "actual_source_docs_HF_SAME2_memory_git_sync_router_accounts_models_network_modified": False,
}
path = HERE / "fresh-runtime-union-packet-01a16039.json"
write(path, packet)
print(json.dumps({"packet": str(path), "sha256": sha(path), "entries": len(evidence),
                  "observed_cases_each_leg": 53, "legs": 4, "old_suites": 0, "causal": 0}))
