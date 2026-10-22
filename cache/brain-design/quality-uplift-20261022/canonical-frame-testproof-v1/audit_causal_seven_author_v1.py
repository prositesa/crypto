"""Completed causal raw/source/first-oracle audit; no runtime or product imports."""

import ast
import base64
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
RUN = HERE / "causal-runtime/run0001"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
load = lambda path: json.loads(path.read_bytes())
metadata_path = HERE / "causal-seven-metadata-v1.json"
assert sha(metadata_path.read_bytes()) == "9873dcb38a332091cdaf068eb9db4f27226e4353f5e17759e19803067ade1989"
metadata = load(metadata_path)
grant_path = HERE / "causal-runtime-root-grant-20261022.json"
assert sha(grant_path.read_bytes()) == "600aac9276e08acdb9b594e00c3d76e1a72a787e4efb84fc0a3bd766587db0ae"
assert sha((HERE / "causal7-metadata-completed-root-review-v1.json").read_bytes()) == "2b090402ed74cb64230c7b9af9386e49776b186ea285554119c7cd307babcec0"
terminal = load(RUN / "terminal.json")
assert terminal["status"] == "FINITE7_TERMINAL_NEEDS_DUAL_CAUSAL_AUDIT"
assert len(terminal["records"]) == 7
assert terminal["metadata_sha256"] == sha(metadata_path.read_bytes())
assert terminal["release_sha256"] == sha(grant_path.read_bytes())
fixture, test = metadata["fixture_path"], metadata["unchanged_test_path"]
pins = metadata["source24_baseline_pins"]
baseline = (HERE / "source" / fixture).read_bytes()
baseline_audit = load(HERE / "fresh-four-completed-author-audit-v1.json")
for rel, h in pins.items():
    assert sha((HERE / "source" / rel).read_bytes()) == h
    if rel not in {fixture, test}:
        assert sha((ROOT / rel).read_bytes()) == h
expected_oracles = {
    "CF01_header_omitted": ("AssertionError: assert '", "assert answer.request_frame_sha256 == hashlib.sha256(sent[0]).hexdigest()"),
    "CF02_mutable_DTO_port": ("trader_domain.brain_grounding.GroundingContractError: grounding contract refused: UNAVAILABLE", "answer = exchange_prepared_frame_once(owner, port)"),
    "CF03_account_identity_neutralized": ("Failed: DID NOT RAISE GroundingContractError", "with pytest.raises(GroundingContractError) as caught:"),
    "CF05_fabricated_port_abstain": ("Failed: DID NOT RAISE GroundingContractError", "with pytest.raises(GroundingContractError) as caught:"),
    "CF06_port_donates_validation_code": ("AssertionError: assert 'IDENTITY' == 'UNAVAILABLE'", "assert error.code == code"),
    "CF07_predecode_cap_removed": ("AssertionError: assert 1 == 0", 'assert len(decoded) == (0 if case == "over_bytes" else 1)'),
}
records = []
for case, term in zip(metadata["recipes"], terminal["records"], strict=True):
    identity = case["id"]
    folder = RUN / identity
    assert term["id"] == identity
    assert term["receipt_sha256"] == sha((folder / "receipt.json").read_bytes())
    receipt, start, hook = load(folder / "receipt.json"), load(folder / "start.json"), load(folder / "hook.json")
    assert load(folder / "case.json") == case
    assert start["case"] == case and start["expected_single_nodeid"] == case["target"]
    assert case["target"] in baseline_audit["actual_collected_unique_nodeids"]
    mutated = baseline
    for recipe in case["recipe"]:
        before, after = recipe["before_utf8"].encode(), recipe["after_utf8"].encode()
        assert mutated.count(before) == recipe["required_count"] == 1
        mutated = mutated.replace(before, after, 1)
    assert sha(mutated) == case["expected_mutant_fixture_sha256"]
    assert sha(ast.dump(ast.parse(mutated), include_attributes=False).encode()) == case["whole_mutant_AST_sha256"]
    expected_pins = dict(pins)
    expected_pins[fixture] = sha(mutated)
    snapshot = {p.relative_to(folder / "source").as_posix(): sha(p.read_bytes()) for p in (folder / "source").rglob("*") if p.is_file()}
    assert snapshot == expected_pins == start["source_pins"] == load(folder / "pins.json")
    assert receipt["source_before"] == receipt["source_after"] == expected_pins
    assert receipt["source_stable"] and receipt["originals_stable"] and receipt["single_exact_ID"]
    assert not receipt["incidental_type_import_error"]
    assert start["metadata_sha256"] == sha(metadata_path.read_bytes()) and start["release_sha256"] == sha(grant_path.read_bytes())
    assert start["host_sha256"] == sha((HERE / "run_causal_seven_v1.py").read_bytes()) == metadata["guarded_host"]["sha256"]
    assert start["inner_sha256"] == sha((folder / "run_inner.py").read_bytes()) == metadata["prepared_inner"]["sha256"]
    command = start["command"]
    assert command[-1] == case["target"] and command[-3:-1] == ["B", "x86_64"]
    assert command[command.index("--platform") + 1] == "linux/amd64"
    assert "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba" in command
    assert command[command.index("--network") + 1] == "none" and command[command.index("--user") + 1] == "1000:1000"
    assert command[command.index("--memory") + 1] == "512m"
    assert "--read-only" in command and "--pull=never" in command
    assert command[command.index("--cap-drop") + 1] == "ALL" and command[command.index("--security-opt") + 1] == "no-new-privileges"
    mounts = [command[i + 1] for i, word in enumerate(command) if word == "--mount"]
    assert len(mounts) == 2 and all(str(folder) in value and value.endswith(",readonly") for value in mounts)
    assert all(value in command for value in ["PYTHONUTF8=1", "LANG=C.UTF-8", "TZ=UTC", "utf8=1"])
    stdout, stderr = (folder / "stdout.txt").read_bytes(), (folder / "stderr.txt").read_bytes()
    assert sha(stdout) == receipt["stdout_sha256"] and sha(stderr) == receipt["stderr_sha256"]
    text = stdout.decode("utf-8")
    assert not any(word in text for word in ["TypeError:", "ImportError:", "ModuleNotFoundError:"])
    for prefix, name in [("FRAME_HOOK_BASE64 ", "hook.json"), ("FRAME_XML_BASE64 ", "junit.xml")]:
        lines = [line[len(prefix):] for line in text.splitlines() if line.startswith(prefix)]
        assert len(lines) == 1 and base64.b64decode(lines[0], validate=True) == (folder / name).read_bytes()
    proofs = [json.loads(line.split(" ", 1)[1]) for line in text.splitlines() if line.startswith("FRAME_RESULT ")]
    assert proofs == [receipt["proof"]]
    proof = proofs[0]
    assert proof["source_before"] == proof["source_after"] == expected_pins
    assert proof["collected"] == proof["unique"] == 1 and proof["platform"] == "x86_64" and proof["leg"] == "B"
    assert proof["python"] == "3.14.8" and proof["uid"] == 1000 and proof["home"] == "/home/tester"
    assert proof["no_core_or_harness_import"] and proof["original_conftest_absent"]
    assert proof["hook_sha256"] == sha((folder / "hook.json").read_bytes()) and proof["xml_sha256"] == sha((folder / "junit.xml").read_bytes())
    starts = [json.loads(line.split(" ", 1)[1]) for line in text.splitlines() if line.startswith("FRAME_START ")]
    assert len(starts) == 1 and starts[0]["pytest_args"][0] == "--rootdir=/tmp/source" and starts[0]["pytest_args"][-1] == case["target"]
    assert all(flag in starts[0]["pytest_args"] for flag in ["--strict-markers", "--strict-config", "-vv"])
    assert hook["collected"] == [case["target"]] and hook["deselected"] == []
    assert hook["reports"] == proof["reports"] and len(hook["reports"]) == 3
    assert all(r["outcome"] == "passed" for r in hook["collection_reports"])
    assert all(r["nodeid"] == case["target"] for r in hook["reports"])
    assert all(r["outcome"] == "passed" for r in hook["reports"] if r["when"] in {"setup", "teardown"})
    survivor = identity == "CF04_extra_response_verb"
    expected_code = 0 if survivor else 1
    assert receipt["exit"] == proof["exit"] == proof["session_exit"] == hook["pytest_return"] == hook["session_exit"] == expected_code
    call = [r for r in hook["reports"] if r["when"] == "call"]
    assert len(call) == 1 and call[0]["outcome"] == ("passed" if survivor else "failed")
    verbose = re.findall(r"^(tests/unit/brain/test_framed_exchange_boundary\.py::.+?) (PASSED|FAILED)\s+\[", text, re.MULTILINE)
    assert verbose == [(case["target"], "PASSED" if survivor else "FAILED")]
    xml = ET.fromstring((folder / "junit.xml").read_bytes())
    suites, tests, failures = list(xml.iter("testsuite")), list(xml.iter("testcase")), list(xml.iter("failure"))
    assert len(suites) == len(tests) == 1
    assert suites[0].attrib["tests"] == "1" and suites[0].attrib["failures"] == str(expected_code)
    assert suites[0].attrib["errors"] == suites[0].attrib["skipped"] == "0"
    xml_id = tests[0].attrib["classname"].replace(".", "/") + ".py::" + tests[0].attrib["name"]
    assert xml_id == case["target"] and len(failures) == expected_code
    message = ""
    if not survivor:
        message, failure_text = failures[0].attrib["message"], failures[0].text
        prefix, source_assert = expected_oracles[identity]
        assert message.startswith(prefix) and source_assert in failure_text
        assert source_assert in text
        classification = "DISTINGUISHING_FUNCTIONAL_FAILURE_AT_EXPECTED_ORACLE"
    else:
        assert 'LinkVerb.CALL_RESULT, LinkVerb.CALL_CANCEL' in mutated.decode()
        assert 'if type(result) is not BrainCallResult:' in mutated.decode()
        classification = "REDUNDANT_GUARD_SURVIVOR_ZERO_KILL_CREDIT"
    records.append({"id": identity, "target": case["target"], "classification": classification, "observed_exit": expected_code, "collected": 1, "call_failed": expected_code, "call_passed": 1 - expected_code, "setup_teardown_passed": True, "source_mutation_only": fixture, "mutant_fixture_sha256": sha(mutated), "all_other23_snapshot_files_baseline_exact": True, "no_incidental_error": True, "first_oracle_message_prefix": message[:220], "first_oracle_message_full_sha256": sha(message.encode()), "evidence_receipt_sha256": sha((folder / "receipt.json").read_bytes()), "stdout_sha256": sha(stdout), "stderr_sha256": sha(stderr), "hook_sha256": proof["hook_sha256"], "xml_sha256": proof["xml_sha256"], "seconds": receipt["seconds"], "attribution_limit": "CF02 observed fixed UNAVAILABLE refusal plus exact source argument change only; no downstream decoding/result/validator assertion credited" if identity == "CF02_mutable_DTO_port" else "CF05 deliberately fictional typed zero-time/hash result is mutant fault only" if identity == "CF05_fabricated_port_abstain" else case.get("equivalence_limit", "Only this finite private fixture property and unchanged selected oracle; no general isolation or readiness claim")})
assert sum(r["call_failed"] for r in records) == 6 and sum(r["call_passed"] for r in records) == 1
out = HERE / "causal-seven-completed-author-audit-v1.json"
assert not out.exists()
report = {"status": "AUTHOR_RAW_SOURCE_CAUSAL_CLOSED_SIX_FUNCTIONAL_FAILURES_ONE_REDUNDANT_GUARD_SURVIVOR_PENDING_ROOT_PEER", "metadata_sha256": sha(metadata_path.read_bytes()), "release_sha256": sha(grant_path.read_bytes()), "terminal_sha256": sha((RUN / "terminal.json").read_bytes()), "cases": records, "no_baseline52_rerun": True, "baseline24_still_exact": pins, "no_further_runtime_started": True, "scope": "PRIVATE TEST FIXTURE ONLY; actual B8/CFE-S01 NONCLEAR. No original source/test assertion edits, no second-guard weakening, no mutation score or production/delivery/clock/admission/journal/risk/execution claim.", "audit_helper_sha256": sha(Path(__file__).read_bytes())}
raw = (json.dumps(report, indent=2) + "\n").encode()
out.write_bytes(raw)
print(json.dumps({"path": str(out), "sha256": sha(raw), "functional_failures": 6, "survivor_zero_kill": 1, "status": report["status"]}))
