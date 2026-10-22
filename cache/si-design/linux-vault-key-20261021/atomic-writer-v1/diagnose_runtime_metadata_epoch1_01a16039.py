"""Read terminal raw evidence only; never run/import product or tests."""
import hashlib
import json
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

here = Path(__file__).resolve().parent
run = here / "fresh-runtime/epoch-1792645637543712300"
out = run / "amd64-A"
digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
pins = json.loads((run / "source21-pins.json").read_bytes())
harness_pins = json.loads((run / "harness-pins.json").read_bytes())
assert digest(here / "run_fresh_runtime_01a16039.py") == harness_pins["host_runner"]
shutil.copyfile(here / "run_fresh_runtime_01a16039.py", run / "host_runner_epoch1.py")
receipt = json.loads((out / "receipt.json").read_bytes())
proof = json.loads((out / "proof.json").read_bytes())
terminal = json.loads((run / "terminal.json").read_bytes())
stdout = (out / "stdout.txt").read_bytes()
assert digest(out / "stdout.txt") == receipt["stdout_sha256"]
assert digest(out / "stderr.txt") == receipt["stderr_sha256"]
assert receipt["exit"] == 92 and proof["pytest_exit"] == 0
assert terminal["status"] == "RED_STOPPED" and len(terminal["legs"]) == 1
assert proof["collection_errors"] == []
ids = proof["collected_unique_nodeids"]
assert len(ids) == len(set(ids)) == 53
assert len(proof["families"]) == 22
assert all(node.startswith("::test_") for node in ids)
assert len(proof["reports"]) == 159
assert all(row["outcome"] == "passed" for row in proof["reports"])
for phase in ("setup", "call", "teardown"):
    assert [r["nodeid"] for r in proof["reports"] if r["when"] == phase] == ids
pattern = (rb"^\.\./\.\./control(?P<suffix>::test_\S+) <- "
           rb"\.\./tmp/source/tests/safebox/vault/test_atomic_file_replace\.py PASSED \[\s*\d+%\]$")
matches = [match.group("suffix").decode("utf-8")
           for match in re.finditer(pattern, stdout, re.MULTILINE)]
assert matches == ids
target = "tests/safebox/vault/test_atomic_file_replace.py"
assert proof["pytest_command"][-1] == target
assert proof["source21_before_after_exact"] and not proof["unexpected_product_or_old_test_modules"]
xml = ET.fromstring((out / "report.xml").read_bytes())
suite = xml.find("testsuite")
assert suite is not None
assert {k: suite.attrib[k] for k in ("tests", "failures", "errors", "skipped")} == {
    "tests": "53", "failures": "0", "errors": "0", "skipped": "0"}
cases = suite.findall("testcase")
assert [case.attrib["name"] for case in cases] == [node[2:] for node in ids]
assert all(len(case) == 0 for case in cases)
assert digest(out / "report.xml") == proof["junit_raw_sha256"]
for base in (here / "source", here / "frozen-source21", run / "source"):
    actual = {p.relative_to(base).as_posix(): digest(p)
              for p in sorted(base.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}
    assert actual == pins
result = {
    "status": "AUTHOR_TERMINAL_METADATA_DIAGNOSIS_ONLY_NOT_RUNTIME_RELEASE",
    "original_terminal_sha256": digest(run / "terminal.json"),
    "original_receipt_sha256": digest(out / "receipt.json"),
    "original_host_runner_sha256": digest(run / "host_runner_epoch1.py"),
    "original_raw_stdout_sha256": digest(out / "stdout.txt"),
    "original_raw_stderr_sha256": digest(out / "stderr.txt"),
    "original_raw_junit_sha256": digest(out / "report.xml"),
    "original_harness_exit": 92,
    "pytest_exit": 0,
    "observed_cases": 53,
    "observed_families": 22,
    "setup_call_teardown_all_passed": True,
    "collection_errors_failures_skips": 0,
    "rootdir": "/control from -c /control/pytest.ini; no explicit --rootdir",
    "error": "Author harness expected source-relative nodeids, but pytest root outside source generated ::test identities; inner prefix check and host vv regex rejected them after all tests passed.",
    "independent_raw_correspondence": "53 unique hook suffixes == 53 -vv lines each arrow-linked to exact /tmp/source NEW module == 53 raw JUnit testcase names in order; 159 setup/call/teardown reports all passed.",
    "successful_raw_vv_suffixes": matches,
    "source21_unchanged": True,
    "source_or_test_changes": False,
    "metadata_repair_proposal": "Keep RED92/terminal/raw/harness unchanged. Add --rootdir=/tmp/source in separate host+inner harness epoch for the three unexecuted legs; do not rerun successful AMD64-A. Root and independent audit must approve reuse before continuation.",
    "unexecuted_legs": ["amd64-B", "arm64-A", "arm64-B"],
    "causal_checks_old_suites_or_actual_acceptance": False,
}
path = run / "metadata-diagnosis-author-01a16039.json"
assert not path.exists()
path.write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"report": str(path), "sha256": digest(path), "observed_passed": 53}))
