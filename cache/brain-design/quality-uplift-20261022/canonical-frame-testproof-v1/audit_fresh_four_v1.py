"""Completed raw/IDs/source audit only; no pytest or product imports."""

import ast
import base64
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
RUN = HERE / "fresh-runtime/run0001"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
load = lambda path: json.loads(path.read_bytes())
packet = load(HERE / "packet.json")
assert sha((HERE / "packet.json").read_bytes()) == "9f314a998f7ae8ba9fe836863fc4462994ffc3b99eb40e759fcdfad2c41f76c8"
grant = HERE / "fresh-runtime-root-grant-20261022.json"
assert sha(grant.read_bytes()) == "ba617e18c7e0e60528fd51e91b12acb81e69f663996b5f6e7ea9043ce94322a9"
terminal = load(RUN / "terminal.json")
assert terminal["status"] == "FOUR_TERMINAL_NEEDS_COMPLETED_AUDIT" and terminal["completed_legs"] == 4
pins = packet["source_pins"]
assert len(pins) == 24
for rel, h in pins.items():
    assert sha((HERE / "source" / rel).read_bytes()) == h
    assert sha((RUN / "source" / rel).read_bytes()) == h
    if rel not in packet["new2"]:
        assert sha((ROOT / rel).read_bytes()) == h
expected_counts = {}
target = "tests/unit/brain/test_framed_exchange_boundary.py"
for node in ast.parse((HERE / "source" / target).read_bytes()).body:
    if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
        count = 1
        for dec in node.decorator_list:
            if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize":
                assert isinstance(dec.args[1], (ast.List, ast.Tuple))
                count *= len(dec.args[1].elts)
        expected_counts[target + "::" + node.name] = count
assert len(expected_counts) == 19 and sum(expected_counts.values()) == 52
all_ids = None
rows = []
for stem in ["amd64-A", "amd64-B", "arm64-A", "arm64-B"]:
    folder = RUN / stem
    r = load(folder / "receipt.json")
    start = load(folder / "start.json")
    assert start["command"] == r["command"]
    command = r["command"]
    assert command[command.index("--network") + 1] == "none"
    assert command[command.index("--user") + 1] == "1000:1000"
    assert command[command.index("--memory") + 1] == "512m"
    assert command[command.index("--cap-drop") + 1] == "ALL"
    assert command[command.index("--security-opt") + 1] == "no-new-privileges"
    assert "--read-only" in command and "--pull=never" in command
    mounts = [command[i + 1] for i, word in enumerate(command) if word == "--mount"]
    assert len(mounts) == 2 and all(value.endswith(",readonly") for value in mounts)
    assert all(str(RUN) in value for value in mounts)
    assert command[command.index("--tmpfs") + 1] == "/tmp:rw,exec,mode=1777,size=268435456"
    assert r["exit"] == 0 and r["source_stable"]
    assert r["source_before"] == r["source_after"] == r["snapshot_after"] == pins
    assert r["actual_original_dependencies_after"] == {rel: h for rel, h in pins.items() if rel not in packet["new2"]}
    assert start["source_pins"] == pins
    assert start["inner_sha256"] == sha((RUN / "run_inner.py").read_bytes())
    assert start["host_sha256"] == sha((RUN / "run_fresh_four_v1.py").read_bytes())
    assert start["grant_sha256"] == sha(grant.read_bytes())
    stdout, stderr = (folder / "stdout.txt").read_bytes(), (folder / "stderr.txt").read_bytes()
    assert sha(stdout) == r["stdout_sha256"] and sha(stderr) == r["stderr_sha256"]
    text = stdout.decode("utf-8")
    for prefix, name in [("FRAME_HOOK_BASE64 ", "hook.json"), ("FRAME_XML_BASE64 ", "junit.xml")]:
        lines = [line[len(prefix):] for line in text.splitlines() if line.startswith(prefix)]
        assert len(lines) == 1
        assert base64.b64decode(lines[0], validate=True) == (folder / name).read_bytes()
    result_lines = [line.split(" ", 1)[1] for line in text.splitlines() if line.startswith("FRAME_RESULT ")]
    assert len(result_lines) == 1 and json.loads(result_lines[0]) == r["proof"]
    proof = r["proof"]
    assert proof["source_before"] == proof["source_after"] == pins
    assert proof["exit"] == proof["session_exit"] == 0
    assert proof["collected"] == proof["unique"] == proof["call_passed"] == 52
    assert proof["python"] == "3.14.8" and proof["uid"] == 1000 and proof["home"] == "/home/tester"
    assert proof["leg"] == stem[-1]
    assert proof["platform"] == ("x86_64" if stem.startswith("amd64") else "aarch64")
    assert proof["no_core_or_harness_import"] and proof["original_conftest_absent"]
    assert proof["hook_sha256"] == sha((folder / "hook.json").read_bytes())
    assert proof["xml_sha256"] == sha((folder / "junit.xml").read_bytes())
    first = [line.split(" ", 1)[1] for line in text.splitlines() if line.startswith("FRAME_START ")]
    assert len(first) == 1
    first = json.loads(first[0])
    assert first["pytest_args"][0] == "--rootdir=/tmp/source"
    assert "--strict-markers" in first["pytest_args"] and "--strict-config" in first["pytest_args"] and "-vv" in first["pytest_args"]
    assert first["pytest_args"][-1] == target
    assert first["utf8_mode"] == int(stem.endswith("B"))
    if stem.endswith("A"):
        assert first["LC_ALL"] == "C" and first["locale_encoding"] == "ANSI_X3.4-1968"
    else:
        assert first["LANG"] == "C.UTF-8" and first["TZ"] == "UTC"
    hook = load(folder / "hook.json")
    ids = hook["collected"]
    assert len(ids) == len(set(ids)) == 52
    assert hook["deselected"] == [] and hook["pytest_return"] == hook["session_exit"] == 0
    assert all(row["outcome"] == "passed" for row in hook["collection_reports"])
    assert hook["reports"] == proof["reports"]
    assert len(hook["reports"]) == 156
    for phase in ["setup", "call", "teardown"]:
        reports = [row for row in hook["reports"] if row["when"] == phase]
        assert len(reports) == 52 and all(row["outcome"] == "passed" for row in reports)
        assert {row["nodeid"] for row in reports} == set(ids)
    assert Counter(node.split("[", 1)[0] for node in ids) == expected_counts
    verbose_ids = re.findall(r"^(tests/unit/brain/test_framed_exchange_boundary\.py::.+?) PASSED\s+\[", text, re.MULTILINE)
    assert len(verbose_ids) == len(set(verbose_ids)) == 52 and set(verbose_ids) == set(ids)
    xml = ET.fromstring((folder / "junit.xml").read_bytes())
    suites = list(xml.iter("testsuite"))
    assert len(suites) == 1
    suite = suites[0]
    assert suite.attrib["tests"] == "52" and all(suite.attrib[key] == "0" for key in ["failures", "errors", "skipped"])
    cases = list(xml.iter("testcase"))
    xml_ids = [case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"] for case in cases]
    assert len(xml_ids) == len(set(xml_ids)) == 52 and set(xml_ids) == set(ids)
    assert all(len(case) == 0 for case in cases)
    if all_ids is None:
        all_ids = ids
    else:
        assert set(all_ids) == set(ids)
    assert re.search(r"\b52 passed in ", text)
    rows.append({"leg": stem, "receipt_sha256": sha((folder / "receipt.json").read_bytes()), "stdout_sha256": sha(stdout), "stderr_sha256": sha(stderr), "hook_sha256": proof["hook_sha256"], "xml_sha256": proof["xml_sha256"], "actual_unique_successful_ids": 52, "failed_errors_skipped_deselected": 0, "seconds": r["seconds"], "image": r["image"], "originals_raw_exact": True})
out = HERE / "fresh-four-completed-author-audit-v1.json"
assert not out.exists()
report = {"status": "CLEAR_PRIVATE_TEST_ONLY_FRESH_FOUR_OBSERVED_52_EACH_READY_FOR_ROOT_AND_PEER_AUDITS", "packet_sha256": sha((HERE / "packet.json").read_bytes()), "grant_sha256": sha(grant.read_bytes()), "terminal_sha256": sha((RUN / "terminal.json").read_bytes()), "harness_pins": {name: sha((RUN / name).read_bytes()) for name in ["run_inner.py", "run_fresh_four_v1.py"]}, "source24_exact": pins, "actual_collected_unique_nodeids": sorted(all_ids), "actual_module_counts": expected_counts, "four_legs": rows, "acceptance_scope": "Private fixture52 fresh once per leg only; no original conftest/full gate/old139/actual owner/admission/delivery claim; CFE-S01 remains NONCLEAR", "causal_execution": "NOT GRANTED OR RUN", "audit_helper_sha256": sha(Path(__file__).read_bytes()), "audit_runtime_imports_or_execution": False}
raw = (json.dumps(report, indent=2) + "\n").encode()
out.write_bytes(raw)
print(json.dumps({"path": str(out), "sha256": sha(raw), "legs": 4, "observed_each": 52, "status": report["status"]}))
