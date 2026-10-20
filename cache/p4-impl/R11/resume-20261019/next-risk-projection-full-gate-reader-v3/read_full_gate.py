"""Read-only fresh configured-risk projection gate proof; whole R11/ENTRY stay false."""

import argparse
import base64
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
BASELINE_PINS_SHA = "278b4fd1222a5fcb5c4b9adf83095b9a7fac0d52d5ba973aec45ca828af95e02"
RAW_NAMES = (
    "summary.json",
    "observed-ledger.json",
    "failures.json",
    "tools.log",
    "pytest-A.log",
    "pytest-B.log",
)
COMMON = "tests/unit/risk/test_paper_config_source.py::"
NATIVE = "tests/unit/ctl/test_paper_config_wiring.py::"
HANDOFF = "docs/HANDOFF.md"
OWNED = (
    "src/trader_domain/paper_config.py",
    "src/trader/risk/paper_config.py",
    "src/trader/admin/ctl/virtual_account.py",
    "tests/unit/risk/test_paper_config_source.py",
    "tests/unit/ctl/test_paper_config_wiring.py",
)
SAVED = {}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def regular(path):
    path = Path(path)
    if not path.is_absolute():
        path = ROOT / path
    if not path.is_relative_to(ROOT) or path.resolve(strict=True) != path.absolute():
        raise ValueError("canonical project path required")
    if not path.is_file() or path.is_symlink() or path.is_junction():
        raise ValueError("regular nonlinked file required")
    return path


def saved(path, digest=None):
    path = regular(path)
    if path not in SAVED:
        SAVED[path] = path.read_bytes()
    raw = SAVED[path]
    if digest is not None and sha(raw) != digest:
        raise ValueError("explicit input SHA differs: " + str(path))
    return raw


def document(path, digest=None):
    return json.loads(saved(path, digest))


def result(raw):
    prefix = "LINUX-GATE-RESULT "
    rows = [
        line[len(prefix) :] for line in raw.decode("utf-8").splitlines() if line.startswith(prefix)
    ]
    if len(rows) != 1:
        raise ValueError("exactly one actual result marker required")
    return json.loads(rows[0])


def marker(raw, prefix):
    rows = [
        line[len(prefix) :] for line in raw.decode("utf-8").splitlines() if line.startswith(prefix)
    ]
    assert len(rows) == 1, "exactly one actual diagnostic/proof marker required"
    return json.loads(rows[0])


def raw_stream(row):
    raw = saved(row["path"], row["sha256"])
    if "bytes" in row:
        assert len(raw) == row["bytes"]
    return raw


def signatures(rows, with_leg=False):
    fields = ("id", "kind", "leg", "fingerprint") if with_leg else ("id", "kind", "fingerprint")
    return sorted(tuple(row[field] for field in fields) for row in rows)


def git(*args):
    return subprocess.check_output(["git", "-c", "core.fsmonitor=false", *args], cwd=ROOT)


def inventory(freeze):
    expected = freeze["files"]
    if len(expected) != 945:
        raise ValueError("complete945 freeze required")
    after = {}
    for name, before in expected.items():
        path = regular(ROOT / name)
        raw = path.read_bytes()
        after[name] = {"bytes": len(raw), "sha256": sha(raw)}
        if after[name] != before:
            raise ValueError("frozen source differs: " + name)
    if git("rev-parse", "HEAD").decode().strip() != freeze["head"]:
        raise ValueError("HEAD differs from explicit gate freeze")
    if git("status", "--porcelain"):
        raise ValueError("tracked/untracked working tree not clean")
    paths = {name for name in git("ls-files", "-z").decode().split("\0") if name}
    if paths != set(expected):
        raise ValueError("complete tracked path set differs")
    return after


def verify_original_run(proof, run_freeze):
    expected = hashes(run_freeze)
    for key in ("source_after", "runtime_after"):
        assert set(proof[key]) == set(expected)
        assert proof[key] == expected
    # The pinned original plugin validates its initial945 inventories before
    # collection, then records post-run maps and immutable-input checks. No
    # original proof/hash/XML is rewritten for the later test/HF epochs.


def finite_proof(path, digest, freeze, run_freeze):
    proof = document(path, digest)
    if not proof["complete"] or proof["pytest_exit"] != 0 or proof["collection_reports"]:
        raise ValueError("actual completed finite proof required")
    ids = proof["collected"]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("unique nonempty actual finite collection required")
    raw_xml = base64.b64decode(proof["xml_base64"], validate=True)
    if sha(raw_xml) != proof["xml_sha256"]:
        raise ValueError("finite raw XML hash differs")
    cases = list(ET.fromstring(raw_xml).iter("testcase"))
    xml_ids = [
        case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"] for case in cases
    ]
    if sorted(xml_ids) != sorted(ids) or len(xml_ids) != len(set(xml_ids)):
        raise ValueError("finite XML/collection identities differ")
    if any(child.tag in {"failure", "error", "skipped"} for case in cases for child in case):
        raise ValueError("finite proof includes nonpassing case")
    if Counter((r["nodeid"], r["when"]) for r in proof["phases"]) != Counter(
        (node, phase) for node in ids for phase in ("setup", "call", "teardown")
    ):
        raise ValueError("finite exact phase identities differ")
    if any(row["outcome"] != "passed" or row["wasxfail"] for row in proof["phases"]):
        raise ValueError("finite phase not genuinely passed")
    verify_original_run(proof, run_freeze)
    if not all(
        proof[key] for key in ("inputs_unchanged", "canonical_unchanged", "plugin_unchanged")
    ):
        raise ValueError("finite immutable input proof failed")
    runtime = proof["runtime_root"].replace("\\", "/").rstrip("/")
    for group in ("production", "auxiliary", "test_modules"):
        for imported in proof[group].values():
            origin = imported["path"].replace("\\", "/")
            if not origin.startswith(runtime + "/"):
                raise ValueError("finite import does not belong to actual runtime root")
            relative = origin[len(runtime) + 1 :]
            if imported["sha256"] != freeze["files"][relative]["sha256"]:
                raise ValueError("finite actual import bytes differ from current freeze")
    if not any(node.startswith(COMMON) for node in ids):
        raise ValueError("finite common module has no actual cases")
    return proof


def referenced(row):
    assert type(row) is dict and type(row["path"]) is str
    assert type(row["sha256"]) is str and len(row["sha256"]) == 64
    raw = saved(row["path"], row["sha256"])
    if "bytes" in row:
        assert len(raw) == row["bytes"]
    return json.loads(raw)


def hashes(freeze):
    assert len(freeze["files"]) == 945
    return {name: pin["sha256"] for name, pin in freeze["files"].items()}


def flat_canonical(row, freeze):
    value = referenced(row)
    assert type(value) is dict and len(value) == 945
    assert all(
        type(item) is str and len(item) == 64 and all(c in "0123456789abcdef" for c in item)
        for item in value.values()
    )
    assert value == hashes(freeze)
    return value


def only_handoff(original, current):
    left, right = original["files"], current["files"]
    assert len(left) == len(right) == 945 and set(left) == set(right)
    changed = {name for name in left if left[name] != right[name]}
    assert changed <= {HANDOFF}, changed
    return {name: {"original": left[name], "current": right[name]} for name in sorted(changed)}


def previous_evidence(baseline):
    accepted = referenced(baseline["priorAcceptedReview"])
    assert accepted["gateLedgerAccepted"] is True and accepted["featureAccepted"] is True
    assert accepted["wholeR11Accepted"] is False and accepted["entryAccepted"] is False
    assert accepted["helper_sha256"] == baseline["priorReader"]["sha256"]
    saved(baseline["priorReader"]["path"], baseline["priorReader"]["sha256"])
    prior_freeze = referenced(baseline["priorFreeze"])
    assert accepted["freeze_sha256"] == baseline["priorFreeze"]["sha256"]
    assert prior_freeze["head"] == accepted["head"]
    raw = {}
    for name in RAW_NAMES:
        row = baseline["rawGateFiles"][name]
        raw[name] = saved(row["path"], row["sha256"])
    gate = json.loads(raw["summary.json"])
    assert gate["verdict"] == "GREEN" and not gate["findings"]
    assert gate["head"] == accepted["head"] and gate["counts"] == accepted["counts"]
    red = referenced(baseline["knownRed"])
    assert baseline["knownRed"]["sha256"] == accepted["knownRedSha256"]
    assert red["gate"]["verdict"] == "RED"
    assert red["actualDiagnostic"]["attack_outcome"] == "RETURNED_RUNTIME"
    assert red["actualDiagnostic"]["fake_activation_calls"] > 0
    old_w = finite_proof(
        baseline["priorWindowsProof"]["path"],
        baseline["priorWindowsProof"]["sha256"],
        referenced(baseline["priorWindowsFreeze"]),
        referenced(baseline["priorWindowsFreeze"]),
    )
    old_l = finite_proof(
        baseline["priorLinuxProof"]["path"],
        baseline["priorLinuxProof"]["sha256"],
        referenced(baseline["priorLinuxFreeze"]),
        referenced(baseline["priorLinuxFreeze"]),
    )
    assert (
        len([node for node in old_w["collected"] if node.startswith(COMMON)])
        == accepted["actualFiniteCommonCases"]
    )
    assert (
        len([node for node in old_l["collected"] if node.startswith(NATIVE)])
        == accepted["actualFiniteNativeCases"]
    )
    return gate, raw, old_w, old_l


def historical_projection(baseline):
    old = referenced(baseline["unacceptedFreeze"])
    flat_canonical(baseline["unacceptedCanonical"], old)
    original = referenced(baseline["diagnosticOriginalFreeze"])
    original_canonical = referenced(baseline["diagnosticOriginalCanonical"])
    assert original["files"] == old["files"] == original_canonical
    assert original["head"] == old["head"]
    amendment = referenced(baseline["canonicalAmendment"])
    assert amendment["old"] == {
        "freeze": baseline["diagnosticOriginalFreeze"]["sha256"],
        "canonical": baseline["diagnosticOriginalCanonical"]["sha256"],
        "application": baseline["originalApplication"]["sha256"],
    }
    assert amendment["current"] == {
        "freeze": baseline["unacceptedFreeze"]["sha256"],
        "canonical": baseline["unacceptedCanonical"]["sha256"],
        "application": baseline["priorProjectionApplication"]["sha256"],
    }
    assert amendment["canonicalRepresentationOnlyCorrected"] is True
    assert amendment["productSourceChanged"] is False
    assert amendment["all945FilesSameExactMap"] is True
    referenced(baseline["originalApplication"])
    old_adoption = referenced(baseline["priorProjectionAdoption"])
    old_application = referenced(baseline["priorProjectionApplication"])
    assert old["adoption_sha256"] == baseline["priorProjectionAdoption"]["sha256"]
    assert old_application["adoption_sha256"] == old["adoption_sha256"]
    assert old_application["freeze_sha256"] == baseline["unacceptedFreeze"]["sha256"]
    assert old_application["canonical_sha256"] == baseline["unacceptedCanonical"]["sha256"]
    assert old_adoption["claimHead"] == old_application["head"] == old["head"]
    historical_owner = referenced(baseline["historicalOwnerDiagnostic"])
    saved(
        baseline["historicalOwnerDiagnosticHelper"]["path"],
        baseline["historicalOwnerDiagnosticHelper"]["sha256"],
    )
    assert historical_owner["freeze"]["sha256"] == baseline["diagnosticOriginalFreeze"]["sha256"]
    assert historical_owner["diagnostic"]["native_sha256"] == old["files"][OWNED[2]]["sha256"]
    assert historical_owner["wholeR11Accepted"] is False
    red = referenced(baseline["knownPropertyRed"])
    assert red["freeze_sha256"] == baseline["unacceptedFreeze"]["sha256"]
    assert red["featureAccepted"] is red["wholeR11Accepted"] is red["entryAccepted"] is False
    assert red["gate"]["verdict"] == "RED" and red["gate"]["outerExit"] == 1
    measured = red["actualDiagnostic"]
    assert measured["all945SourceAndRuntimeBeforeAfterExact"] is True
    assert measured["native_sha256"] == old["files"][OWNED[2]]["sha256"]
    assert measured["healthy_control"]["configuration_availability"] == "ACTIVE"
    assert {case["target"] for case in measured["attacks"]} == {
        "ContractFamily.value",
        "LimitOrdering.smaller",
    }
    assert len(measured["attacks"]) == 2
    assert all(
        case["outcome"] == "RETURNED_RUNTIME" and case["donor_call_count"] == 1
        for case in measured["attacks"]
    )
    raw = baseline["knownPropertyRaw"]
    old_summary = referenced(raw["summary"])
    old_outer = referenced(raw["outerExecution"])
    old_log = saved(raw["runLog"]["path"], raw["runLog"]["sha256"])
    assert raw["summary"]["sha256"] == red["gate"]["summarySha256"]
    assert raw["runLog"]["sha256"] == red["gate"]["runLogSha256"]
    assert raw["outerExecution"]["sha256"] == red["gate"]["outerReceiptSha256"]
    assert old_summary["verdict"] == "RED" and old_outer["exit_code"] == 1
    assert marker(old_log, "SOURCE-PROPERTY-DIAGNOSTIC ") == measured
    failed = referenced(baseline["knownFocusedRed"])
    stopped = referenced(baseline["knownWindowsStopped"])
    first_l = referenced(baseline["firstLinuxResult"])
    first_w = referenced(baseline["firstWindowsResult"])
    assert failed["freeze_sha256"] == baseline["unacceptedFreeze"]["sha256"]
    assert failed["outerExit"] == first_l["exit"] == 1
    assert failed["rawResult"]["sha256"] == baseline["firstLinuxResult"]["sha256"]
    assert failed["actualOutcome"] == {"passed": 540, "failed": 1}
    assert failed["featureAccepted"] is False
    assert stopped["featureAccepted"] is False
    assert stopped["result"]["sha256"] == baseline["firstWindowsResult"]["sha256"]
    assert stopped["result"]["exit"] == first_w["exit"] == 4294967295
    for outcome in (first_l, first_w):
        assert outcome["all945BeforeAfterExact"] is True
        assert outcome["canonical_sha256"] == baseline["unacceptedCanonical"]["sha256"]
        for stream in ("stdout", "stderr"):
            saved(outcome[stream]["path"], outcome[stream]["sha256"])
    return old


def property_adoption_context(baseline, current):
    old = historical_projection(baseline)
    actual = referenced(baseline["actualFreeze"])
    flat_canonical(baseline["actualCanonical"], actual)
    assert actual["canonical_sha256"] == baseline["actualCanonical"]["sha256"]
    assert actual["canonicalFile"] == baseline["actualCanonical"]["path"]
    adoption = referenced(baseline["adoption"])
    application = referenced(baseline["application"])
    assert actual["adoption_sha256"] == baseline["adoption"]["sha256"]
    assert application["adoption_sha256"] == baseline["adoption"]["sha256"]
    assert application["freeze_sha256"] == baseline["actualFreeze"]["sha256"]
    assert application["canonical_sha256"] == baseline["actualCanonical"]["sha256"]
    assert adoption["claimHead"] == application["head"] == actual["head"] == old["head"]
    assert adoption["priorAdoption_sha256"] == baseline["priorProjectionAdoption"]["sha256"]
    assert adoption["priorActualFreeze"]["sha256"] == baseline["unacceptedFreeze"]["sha256"]
    assert actual["priorActualFreeze_sha256"] == baseline["unacceptedFreeze"]["sha256"]
    assert actual["sourcePropertyKnownRedSha256"] == baseline["knownPropertyRed"]["sha256"]
    assert adoption["knownSourcePropertyRedSha256"] == baseline["knownPropertyRed"]["sha256"]
    assert (
        application["priorApplication_sha256"] == baseline["priorProjectionApplication"]["sha256"]
    )
    assert application["metadataAmendmentOnly"] is actual["metadataAmendmentOnly"] is False
    assert application["source945MapUnchanged"] is actual["source945MapEqualToOriginal"] is False
    assert set(application["changedPaths"]) == set(actual["actualChangedPaths"]) == set(OWNED)
    assert application["actual5MatchCandidates"] is application["other940FilesUnchanged"] is True
    assert application["other943PreviousFilesUnchanged"] is True
    claim = referenced(adoption["claimFreeze"])
    assert application["beforeSource945_sha256"] == adoption["claimFreeze"]["sha256"]
    assert set(claim["files"]) == set(actual["files"]) == set(old["files"])
    assert {
        name for name in claim["files"] if claim["files"][name] != actual["files"][name]
    } == set(OWNED)
    assert {row["target"] for row in adoption["apply"]} == set(OWNED)
    assert len(adoption["apply"]) == len(OWNED)
    for row in adoption["apply"]:
        name = row["target"]
        assert row["before"] == claim["files"][name]["sha256"]
        assert {"bytes": row["bytes"], "sha256": row["after"]} == actual["files"][name]
        saved(row["before_file"], row["before"])
        saved(row["candidate"], row["after"])
    repaired = {OWNED[2], OWNED[4]}
    assert {
        name for name in old["files"] if old["files"][name] != actual["files"][name]
    } == repaired
    assert (
        set(actual["lastRepairChangedPaths"]) == set(application["repairChangedPaths"]) == repaired
    )
    assert len(adoption["repairApply"]) == len(application["repairPreimages"]) == 2
    assert {row["target"] for row in adoption["repairApply"]} == repaired
    for row in adoption["repairApply"]:
        name = row["target"]
        assert row["before"] == old["files"][name]["sha256"]
        assert {"bytes": row["bytes"], "sha256": row["after"]} == actual["files"][name]
        saved(row["before_file"], row["before"])
        saved(row["candidate"], row["after"])
    return actual, only_handoff(actual, current)


def enum_historical(baseline):
    previous = referenced(baseline["historicalProjectionFullFreeze"])
    flat_canonical(baseline["historicalProjectionFullCanonical"], previous)
    property_actual, _ = property_adoption_context(baseline, previous)
    old_book = referenced(baseline["historicalProjectionBookkeeping"])
    old_checkpoint = referenced(baseline["historicalProjectionFiniteCheckpoint"])
    assert old_book["full_freeze_sha256"] == baseline["historicalProjectionFullFreeze"]["sha256"]
    assert (
        old_book["checkpoint_sha256"] == baseline["historicalProjectionFiniteCheckpoint"]["sha256"]
    )
    assert old_book["after_sha256"] == previous["files"][HANDOFF]["sha256"]
    for leg, key in (
        ("windows", "historicalProjectionWindowsProof"),
        ("linux", "historicalProjectionLinuxProof"),
    ):
        proof = referenced(baseline[key])
        verify_original_run(proof, property_actual)
        assert proof["complete"] is True and proof["pytest_exit"] == 0
        assert old_book[leg + "_proof_sha256"] == baseline[key]["sha256"]
        assert old_book[leg + "_run_freeze_sha256"] == baseline["actualFreeze"]["sha256"]
        assert old_book[leg + "_before_sha256"] == property_actual["files"][HANDOFF]["sha256"]
    assert old_checkpoint["schema"] == "same-r11-risk-projection-finite-checkpoint-v1"
    red = referenced(baseline["knownEnumRed"])
    assert red["featureAccepted"] is red["wholeR11Accepted"] is red["entryAccepted"] is False
    assert red["freeze_sha256"] == baseline["historicalProjectionFullFreeze"]["sha256"]
    assert red["sourceHead"] == previous["head"]
    measured = red["actualDiagnostic"]
    assert measured["schema"] == "same-r11-actual-enum-origin-dispatch-diagnostic-v1"
    assert measured["freeze_sha256"] == red["freeze_sha256"]
    assert measured["source_head"] == previous["head"]
    assert measured["all945SourceAndRuntimeBeforeAfterExact"] is True
    assert measured["native_sha256"] == previous["files"][OWNED[2]]["sha256"]
    assert measured["production_and_test_pins"] == {
        name: previous["files"][name]["sha256"] for name in (OWNED[1], OWNED[2], OWNED[4])
    }
    control = measured["healthy_control"]
    assert control["configuration_availability"] == "ACTIVE"
    assert control["configured_actor_row"]["actor_kind"] == "HUMAN"
    assert control["actual_http_requests"] == 1 and control["transport_closed"] is False
    assert len(measured["attacks"]) == 2
    assert {row["target"] for row in measured["attacks"]} == {"KeyClass.value", "ActorKind.value"}
    assert measured["any_donor_executed"] is True
    for case in measured["attacks"]:
        assert case["outcome"] == "RETURNED_RUNTIME"
        assert case["configuration_availability"] == "ACTIVE"
        assert case["donor_call_count"] == 1 and case["donor_calls"] == [case["target"]]
        assert case["actual_http_requests"] == 1 and case["transport_closed"] is False
        assert case["original_class_namespaces_restored"] is True
    diagnosis = red["diagnosticGate"]
    assert diagnosis["verdict"] == "RED" and diagnosis["outerExit"] == 1
    raw_stream(diagnosis["helper"])
    diagnostic_summary = referenced(diagnosis["summary"])
    diagnostic_outer = referenced(diagnosis["outerExecution"])
    diagnostic_log = raw_stream(diagnosis["runLog"])
    diagnostic_stdout, diagnostic_stderr = (
        raw_stream(diagnosis["stdout"]),
        raw_stream(diagnosis["stderr"]),
    )
    assert diagnostic_summary["verdict"] == "RED"
    assert diagnostic_summary["head"] == previous["head"]
    assert diagnostic_outer["exit_code"] == 1 and diagnostic_outer["all945BeforeAfterExact"] is True
    assert diagnostic_outer["freeze_sha256"] == red["freeze_sha256"]
    assert diagnostic_outer["stdout_sha256"] == sha(diagnostic_stdout)
    assert diagnostic_outer["stderr_sha256"] == sha(diagnostic_stderr)
    assert marker(diagnostic_log, "ENUM-ORIGIN-DIAGNOSTIC ") == measured
    assert marker(diagnostic_stdout, "ENUM-ORIGIN-DIAGNOSTIC ") == measured
    raw = {name: raw_stream(baseline["historicalProjectionGateRaw"][name]) for name in RAW_NAMES}
    gate = json.loads(raw["summary.json"])
    gate_outer = referenced(baseline["historicalProjectionGateOuter"])
    assert red["historicalFullGate"]["featureAccepted"] is False
    assert (
        red["historicalFullGate"]["summary"]
        == baseline["historicalProjectionGateRaw"]["summary.json"]
    )
    assert red["historicalFullGate"]["outer"] == baseline["historicalProjectionGateOuter"]
    assert gate["verdict"] == "GREEN" and not gate["findings"]
    assert gate["head"] == gate_outer["head"] == previous["head"]
    assert gate["label"] == "R11-PAPER-RISK-PROJECTION" and gate["run"] == "run-0001"
    assert gate["counts"] == red["historicalFullGate"]["counts"]
    assert gate_outer["freeze_sha256"] == baseline["historicalProjectionFullFreeze"]["sha256"]
    assert gate_outer["exit_code"] == 0 and gate_outer["all945BeforeAfterExact"] is True
    assert raw_stream(gate_outer["stdout"]).decode("utf-8") == gate_outer["output"]
    raw_stream(gate_outer["stderr"])
    for name in ("tools.log", "pytest-A.log", "pytest-B.log"):
        report = result(raw[name])
        assert type(report["steps"]) is dict
    saved(
        baseline["forbiddenUnexecutedReaderV2"]["path"],
        baseline["forbiddenUnexecutedReaderV2"]["sha256"],
    )
    return previous


def adoption_context(baseline, current):
    previous = enum_historical(baseline)
    actual = referenced(baseline["enumActualFreeze"])
    flat_canonical(baseline["enumActualCanonical"], actual)
    adoption = referenced(baseline["enumAdoption"])
    application = referenced(baseline["enumApplication"])
    claim = referenced(baseline["enumClaimFreeze"])
    checkpoint = referenced(baseline["enumClaimCheckpoint"])
    assert actual["enumAdoption_sha256"] == baseline["enumAdoption"]["sha256"]
    assert actual["canonical_sha256"] == baseline["enumActualCanonical"]["sha256"]
    assert actual["canonicalFile"] == baseline["enumActualCanonical"]["path"]
    assert actual["claimFreeze_sha256"] == baseline["enumClaimFreeze"]["sha256"]
    assert actual["priorFullFreeze_sha256"] == baseline["historicalProjectionFullFreeze"]["sha256"]
    assert actual["knownEnumOriginRed_sha256"] == baseline["knownEnumRed"]["sha256"]
    assert adoption["schema"] == "same-r11-enum-origin-two-file-root-adoption-v1"
    assert application["schema"] == "same-r11-enum-origin-two-file-application-v1"
    assert adoption["sameOriginalFivePathClaim"] is True
    for key, expected in (
        ("claimFreeze", "enumClaimFreeze"),
        ("claimCheckpoint", "enumClaimCheckpoint"),
        ("priorRiskAdoption", "adoption"),
        ("priorRiskActualFreeze", "actualFreeze"),
        ("priorFullFreeze", "historicalProjectionFullFreeze"),
        ("knownEnumRed", "knownEnumRed"),
    ):
        assert adoption[key] == baseline[expected]
    assert application["adoption"] == baseline["enumAdoption"]
    assert application["freeze"] == baseline["enumActualFreeze"]
    assert application["canonical"] == baseline["enumActualCanonical"]
    assert actual["head"] == adoption["head"] == application["head"] == claim["head"]
    assert claim["priorFullFreeze_sha256"] == baseline["historicalProjectionFullFreeze"]["sha256"]
    assert claim["lateHandoffOnlyDiff"] == [HANDOFF]
    claim_diff = only_handoff(previous, claim)
    assert set(claim_diff) == {HANDOFF}
    assert checkpoint["prior945Sha256"] == baseline["historicalProjectionFullFreeze"]["sha256"]
    assert checkpoint["knownRedSha256"] == baseline["knownEnumRed"]["sha256"]
    assert checkpoint["actualSourceUnchanged"] is True and checkpoint["featureAccepted"] is False
    handoff = [
        row for row in checkpoint["files"] if row["path"].replace("\\", "/").endswith("/" + HANDOFF)
    ]
    assert len(handoff) == 1
    assert handoff[0]["before"] == previous["files"][HANDOFF]["sha256"]
    assert handoff[0]["after"] == claim["files"][HANDOFF]["sha256"]
    repaired = {OWNED[2], OWNED[4]}
    assert set(actual["files"]) == set(claim["files"]) == set(previous["files"])
    assert {
        name for name in claim["files"] if claim["files"][name] != actual["files"][name]
    } == repaired
    assert {
        name for name in previous["files"] if previous["files"][name] != actual["files"][name]
    } == repaired | {HANDOFF}
    assert set(actual["changedPaths"]) == set(application["changedPaths"]) == repaired
    assert (
        actual["other943ClaimFilesUnchanged"] is application["other943ClaimFilesUnchanged"] is True
    )
    assert (
        application["actualCandidatesExact"]
        is application["allOldDefinitionsAndAssertionsExact"]
        is True
    )
    assert len(adoption["apply"]) == 2 and {row["target"] for row in adoption["apply"]} == repaired
    for row in adoption["apply"]:
        name = row["target"]
        assert row["before"] == claim["files"][name]["sha256"] == previous["files"][name]["sha256"]
        assert {"bytes": row["bytes"], "sha256": row["after"]} == actual["files"][name]
        saved(row["before_file"], row["before"])
        saved(row["candidate"], row["after"])
    for key in ("preservation", "api", "independentReview"):
        referenced(adoption[key])
    for record in (actual, adoption, application):
        assert (
            record["featureAccepted"]
            is record["wholeR11Accepted"]
            is record["entryAccepted"]
            is False
        )
    assert actual["sourceFiveFinalPins"] == {name: actual["files"][name] for name in OWNED}
    return actual, only_handoff(actual, current)


def current_finite(row, baseline, actual, current, previous):
    run_freeze = referenced(row["runFreeze"])
    canonical = flat_canonical(row["canonical"], run_freeze)
    only_handoff(actual, run_freeze)
    differences = only_handoff(run_freeze, current)
    proof = finite_proof(row["proof"]["path"], row["proof"]["sha256"], run_freeze, run_freeze)
    inputs = referenced(row["inputs"])
    assert proof["inputs_sha256"] == row["inputs"]["sha256"]
    assert proof["canonical_sha256"] == row["canonical"]["sha256"] == inputs["canonical_sha256"]
    assert proof["plugin_sha256"] == inputs["plugin_sha256"] == baseline["plugin"]["sha256"]
    saved(baseline["plugin"]["path"], baseline["plugin"]["sha256"])
    assert inputs["canonical"] == canonical
    assert proof["selected_arguments"] == inputs["selectors"] == previous["selected_arguments"]
    assert proof["deselected"] == inputs["expected_deselection"] == previous["deselected"]
    assert proof["runtime_root"] == inputs["runtime_root"] == proof["pytest_rootpath"]
    assert proof["source_root"] == inputs["source_root"]
    assert proof["platform"] == inputs["platform"]
    assert proof["leg"] == inputs["leg"] == previous["leg"]
    assert proof["python"].startswith("3.14.")
    root = proof["runtime_root"].replace("\\", "/").rstrip("/")
    assert proof["pytest_inipath"].replace("\\", "/") == root + "/pyproject.toml"
    assert set(previous["collected"]) <= set(proof["collected"])
    for group in ("production", "auxiliary"):
        for module, relative in inputs[group].items():
            observed = proof[group][module]
            assert observed["path"].replace("\\", "/") == root + "/" + relative
            assert observed["sha256"] == canonical[relative]
    launch = referenced(row["launchResult"])
    config = referenced(row["config"])
    assert launch["schema"] == "same-r11-paper-config-dispatch-repair-finite-launch-result-v1"
    assert launch["leg"] == proof["leg"] and launch["exit"] == 0
    assert launch["all945BeforeAfterExact"] is True
    assert launch["canonical_sha256"] == row["canonical"]["sha256"]
    assert launch["config_sha256"] == row["config"]["sha256"]
    assert config["freeze_sha256"] == row["runFreeze"]["sha256"]
    assert config["canonical_sha256"] == row["canonical"]["sha256"]
    assert launch["command"] == config["legs"][proof["leg"]]["command"]
    stdout = raw_stream(launch["stdout"])
    raw_stream(launch["stderr"])
    assert marker(stdout, "PAPER-CONFIG-PROOF ") == proof
    assert launch["command"][-len(inputs["selectors"]) :] == inputs["selectors"]
    assert "--paper-config-proof-inputs-sha=" + row["inputs"]["sha256"] in launch["command"]
    assert set(proof["test_modules"]) == set(inputs["test_modules"])
    for group in ("production", "auxiliary"):
        assert set(proof[group]) == set(inputs[group])
    return proof, run_freeze, differences


def actual_additions(windows, linux, old_windows, old_linux):
    common_w = {node for node in windows["collected"] if node.startswith(COMMON)}
    common_l = {node for node in linux["collected"] if node.startswith(COMMON)}
    old_common = {node for node in old_windows["collected"] if node.startswith(COMMON)}
    native = {node for node in linux["collected"] if node.startswith(NATIVE)}
    old_native = {node for node in old_linux["collected"] if node.startswith(NATIVE)}
    assert common_w == common_l and common_w and native
    assert old_common == {node for node in old_linux["collected"] if node.startswith(COMMON)}
    assert old_common <= common_w and old_native <= native
    assert not any(node.startswith(NATIVE) for node in windows["collected"])
    new_common, new_native = common_w - old_common, native - old_native
    assert new_common and new_native
    assert set(windows["collected"]) - set(old_windows["collected"]) == new_common
    assert set(linux["collected"]) - set(old_linux["collected"]) == new_common | new_native
    return sorted(new_common), sorted(new_native)


def bookkeeping(row, evidence, windows_run, linux_run, current):
    book = referenced(row)
    assert book["schema"] == "same-r11-risk-projection-finite-handoff-bookkeeping-v1"
    assert book["path"] == HANDOFF
    for key, value in {
        "full_freeze_sha256": evidence["fullFreeze"]["sha256"],
        "windows_proof_sha256": evidence["windows"]["proof"]["sha256"],
        "linux_proof_sha256": evidence["linux"]["proof"]["sha256"],
        "windows_run_freeze_sha256": evidence["windows"]["runFreeze"]["sha256"],
        "linux_run_freeze_sha256": evidence["linux"]["runFreeze"]["sha256"],
        "windows_before_sha256": windows_run["files"][HANDOFF]["sha256"],
        "linux_before_sha256": linux_run["files"][HANDOFF]["sha256"],
        "after_sha256": current["files"][HANDOFF]["sha256"],
    }.items():
        assert book[key] == value, key


def fresh_diagnostic(kind, row, baseline, actual, current):
    assert kind in {"owner", "property", "enum"}
    assert row["helper"] == baseline["expectedDiagnosticHelpers"][kind]
    raw_stream(row["helper"])
    plan = referenced(baseline["expectedDiagnosticPlans"][kind])
    assert plan["helper"] == row["helper"]
    assert row["freeze"] == baseline["enumActualFreeze"]
    assert plan["freeze"]["sha256"] == baseline["enumActualFreeze"]["sha256"]
    assert plan["required_root_adoption_sha256"] == baseline["enumAdoption"]["sha256"]
    assert plan["required_application_sha256"] == baseline["enumApplication"]["sha256"]
    outer = referenced(row["outerExecution"])
    assert outer["exit_code"] == 0
    assert outer["all945BeforeAfterExact"] is True
    assert outer["freeze_sha256"] == baseline["enumActualFreeze"]["sha256"]
    stdout, stderr = raw_stream(row["stdout"]), raw_stream(row["stderr"])
    assert outer["stdout_sha256"] == sha(stdout) and outer["stderr_sha256"] == sha(stderr)
    summary = referenced(row["summary"])
    log = raw_stream(row["runLog"])
    label = (
        "R11-PAPER-RISK-PROJECTION-ENUM-REPAIR-"
        + {"owner": "OWNER", "property": "PROPERTY", "enum": "ORIGIN"}[kind]
        + "-REGRESSION"
    )
    assert summary["label"] == plan["exclusive_label"] == label
    assert summary["head"] == actual["head"]
    assert summary["verdict"] == "GREEN" and not summary["findings"]
    assert all(summary["steps"][name]["exit"] == 0 for name in ("snapshot", "install", "run"))
    prefix = {
        "owner": "OWNER-DISPATCH-DIAGNOSTIC ",
        "property": "SOURCE-PROPERTY-DIAGNOSTIC ",
        "enum": "ENUM-ORIGIN-DIAGNOSTIC ",
    }[kind]
    measured = marker(log, prefix)
    assert marker(stdout, prefix) == measured
    assert measured["python"].startswith("3.14.")
    assert measured["freeze_sha256"] == baseline["enumActualFreeze"]["sha256"]
    assert measured["all945SourceAndRuntimeBeforeAfterExact"] is True
    assert measured["native_origin"] == "/work/src/trader/admin/ctl/virtual_account.py"
    assert measured["native_sha256"] == actual["files"][OWNED[2]]["sha256"]
    assert measured["freeze"] == "/src/" + baseline["enumActualFreeze"]["path"]
    if kind == "owner":
        assert measured["schema"] == "same-r11-owner-dispatch-repaired-explicit-freeze-v2"
        assert measured["control_availability"] == "ACTIVE"
        assert measured["attack_outcome"] == "REJECTED"
        assert measured["fake_activation_calls"] == 0
        assert (
            measured["actual_control_http_requests"] == measured["actual_attack_http_requests"] == 1
        )
        assert measured["transport_closed"] is False
        assert measured["no_source_or_test_edits"] is True
    else:
        expected_schema = (
            "same-r11-actual-source-property-dispatch-diagnostic-v1"
            if kind == "property"
            else "same-r11-actual-enum-origin-dispatch-diagnostic-v1"
        )
        assert measured["schema"] == expected_schema
        assert measured["production_and_test_pins"] == {
            name: actual["files"][name]["sha256"] for name in (OWNED[1], OWNED[2], OWNED[4])
        }
        control = measured["healthy_control"]
        assert control["outcome"] == "RETURNED_RUNTIME"
        assert control["configuration_availability"] == "ACTIVE"
        assert control["root_registration"] is True
        assert control["actual_http_requests"] == 1 and control["transport_closed"] is False
        targets = (
            {"ContractFamily.value", "LimitOrdering.smaller"}
            if kind == "property"
            else {"KeyClass.value", "ActorKind.value"}
        )
        if kind == "enum":
            assert measured["source_head"] == actual["head"]
            assert control["configured_actor_row"] == {
                "key": "exec.intent.ttl_s",
                "source": "CONFIG_ROW",
                "selected_version": 1,
                "actor_kind": "HUMAN",
            }
        attacks = measured["attacks"]
        assert len(attacks) == 2 and {case["target"] for case in attacks} == targets
        for case in attacks:
            assert case["outcome"] == "REJECTED"
            assert case["donor_call_count"] == 0 and case["donor_calls"] == []
            assert case["actual_transport_injections"] == [case["target"]]
            assert case["actual_http_requests"] == 1 and case["transport_closed"] is False
            restored_key = (
                "original_class_namespace_restored"
                if kind == "property"
                else "original_class_namespaces_restored"
            )
            assert case[restored_key] is True
            assert case["configuration_availability"] is None
        assert measured["any_donor_executed"] is measured["source_or_test_edits"] is False
    differences = only_handoff(actual, current)
    return {
        "kind": kind,
        "evidence": row,
        "actualMeasured": measured,
        "diagnosticToCurrentDifferences": differences,
        "passed": True,
    }


def gate_evidence(directory, outer_ref, freeze, freeze_sha256, prior, old_raw, additions):
    directory = Path(directory)
    if not directory.is_absolute():
        directory = ROOT / directory
    assert directory.resolve(strict=True) == directory.absolute()
    assert directory.is_relative_to(ROOT / ".cache" / "linux-gate")
    raw = {name: saved(directory / name) for name in RAW_NAMES}
    gate = json.loads(raw["summary.json"])
    assert gate["verdict"] == "GREEN" and not gate["findings"]
    assert gate["head"] == freeze["head"]
    assert gate["label"] == directory.parent.name == "R11-PAPER-RISK-PROJECTION"
    assert gate["run"] == directory.name == "run-0002"
    outer = referenced(outer_ref)
    assert outer["schema"] == "actual-authoritative-gate-outer-result-v1"
    assert outer["exit_code"] == 0
    assert outer["head"] == freeze["head"]
    assert outer["freeze_sha256"] == freeze_sha256
    assert outer["all945BeforeAfterExact"] is True
    assert raw_stream(outer["stdout"]).decode("utf-8") == outer["output"]
    raw_stream(outer["stderr"])
    assert "GREEN " + gate["label"] in outer["output"]
    assert directory.relative_to(ROOT).as_posix() in outer["output"].replace("\\", "/")
    assert (
        gate["ledger_sha256"]
        == prior["ledger_sha256"]
        == freeze["files"]["scripts/linux_ledger.json"]["sha256"]
    )
    assert gate["baseline_sha256"] == prior["baseline_sha256"] and gate["image"] == prior["image"]
    assert (
        gate["locks"]
        == prior["locks"]
        == {name: freeze["files"][name]["sha256"] for name in prior["locks"]}
    )
    for leg in ("pytest-A", "pytest-B"):
        expected = {**prior["counts"][leg], "passed": prior["counts"][leg]["passed"] + additions}
        assert gate["counts"][leg] == expected
    tools, previous_tools = result(raw["tools.log"]), result(old_raw["tools.log"])
    assert set(tools["steps"]) == set(previous_tools["steps"])
    assert tools["steps"]["mypy"]["exit"] == previous_tools["steps"]["mypy"]["exit"] == 1
    assert tools["steps"]["mypy"]["errors"] == previous_tools["steps"]["mypy"]["errors"]
    assert len(tools["steps"]["mypy"]["errors"]) == 6
    assert all(row["exit"] == 0 for name, row in tools["steps"].items() if name != "mypy")
    failures = []
    for leg in ("A", "B"):
        name = "pytest-" + leg
        current, previous = result(raw[name + ".log"]), result(old_raw[name + ".log"])
        assert set(current["steps"]) == {"snapshot", "install", name}
        assert current["steps"]["snapshot"]["exit"] == current["steps"]["install"]["exit"] == 0
        step, old_step = current["steps"][name], previous["steps"][name]
        assert step["exit"] == step["report"]["exit_status"] == 1
        report, old_report = step["report"], old_step["report"]
        assert report["outcomes"] == gate["counts"][name] and report["deselected"] == 0
        assert signatures(report["failures"]) == signatures(old_report["failures"])
        assert report["skips"] == old_report["skips"]
        failures.extend({**row, "leg": leg} for row in report["failures"])
    ledger, old_ledger = (
        json.loads(raw["observed-ledger.json"]),
        json.loads(old_raw["observed-ledger.json"]),
    )
    actual_failures = json.loads(raw["failures.json"])
    for item in (ledger, actual_failures):
        assert all(item[key] == gate[key] for key in ("head", "label", "run"))
    assert all(ledger[key] == old_ledger[key] for key in ("format", "pytest", "mypy", "skips"))
    assert signatures(actual_failures["failures"], True) == signatures(failures, True)
    assert signatures(actual_failures["failures"], True) == signatures(
        json.loads(old_raw["failures.json"])["failures"], True
    )
    return gate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True)
    parser.add_argument("--evidence-sha", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    own = saved(Path(__file__))
    baseline = document(HERE / "baseline-pins.json", BASELINE_PINS_SHA)
    evidence = document(args.evidence, args.evidence_sha)
    assert evidence["schema"] == "same-r11-risk-projection-enum-repaired-full-gate-input-v3"
    freeze = referenced(evidence["fullFreeze"])
    flat_canonical(evidence["fullCanonical"], freeze)
    prior, old_raw, old_w, old_l = previous_evidence(baseline)
    actual, actual_diff = adoption_context(baseline, freeze)
    before = inventory(freeze)
    windows, wf, wd = current_finite(evidence["windows"], baseline, actual, freeze, old_w)
    linux, lf, ld = current_finite(evidence["linux"], baseline, actual, freeze, old_l)
    fresh_common, fresh_native = actual_additions(windows, linux, old_w, old_l)
    bookkeeping(evidence["bookkeeping"], evidence, wf, lf, freeze)
    assert set(evidence["diagnostics"]) == {"owner", "property", "enum"}
    diagnosis = {
        kind: fresh_diagnostic(kind, evidence["diagnostics"][kind], baseline, actual, freeze)
        for kind in ("owner", "property", "enum")
    }
    additional = len(fresh_common) + len(fresh_native)
    gate = gate_evidence(
        evidence["gateDirectory"],
        evidence["gateOuter"],
        freeze,
        evidence["fullFreeze"]["sha256"],
        prior,
        old_raw,
        additional,
    )
    after = inventory(freeze)
    assert before == after
    for path, raw in SAVED.items():
        assert path.read_bytes() == raw, str(path)
    output = Path(args.out)
    if not output.is_absolute():
        output = ROOT / output
    assert (
        output.is_relative_to(ROOT / ".cache")
        and output.parent.resolve(strict=True) == output.parent.absolute()
    )
    receipt = {
        "schema": "same-r11-risk-projection-enum-repaired-full-gate-review-v3",
        "at": datetime.now(timezone.utc).isoformat(),
        "status": "FRESH_REPAIRED_CONFIGURED_RISK_MODEL_PROJECTION_FINITE_AND_LEDGER_GATE_VERIFIED",
        "gateLedgerAccepted": True,
        "configuredRiskModelProjectionAccepted": True,
        "wholeR11Accepted": False,
        "entryAccepted": False,
        "feeSourceAccepted": False,
        "current18PRiskConfigurationAccepted": False,
        "head": freeze["head"],
        "helper_sha256": sha(own),
        "evidence_sha256": args.evidence_sha,
        "fullFreeze": evidence["fullFreeze"],
        "priorAcceptedReview": baseline["priorAcceptedReview"],
        "priorHistoricalCounts": prior["counts"],
        "counts": gate["counts"],
        "actualFreshCommonCaseIds": fresh_common,
        "actualFreshNativeCaseIds": fresh_native,
        "actualAdditionalPassesEachLeg": additional,
        "oldCollectedIdsPreserved": True,
        "current945BeforeAfterExact": True,
        "all945FiniteRunsCurrentExact": not wd and not ld,
        "windowsOriginal945RunExact": True,
        "linuxOriginal945RunExact": True,
        "windowsHistoricalToCurrentDifferences": wd,
        "linuxHistoricalToCurrentDifferences": ld,
        "adoptionToCurrentDifferences": actual_diff,
        "canonicalFormatCorrection": {
            "originalFreeze": baseline["diagnosticOriginalFreeze"],
            "originalMetadataCanonical": baseline["diagnosticOriginalCanonical"],
            "unacceptedIntermediateFreeze": baseline["unacceptedFreeze"],
            "intermediateFlatCanonical": baseline["unacceptedCanonical"],
            "currentRepairedFreeze": baseline["actualFreeze"],
            "currentRepairedFlatCanonical": baseline["actualCanonical"],
            "amendment": baseline["canonicalAmendment"],
            "originalAndIntermediate945SourceMapsExact": True,
            "currentRepairExactlyTwoSourceMapChanges": True,
            "artifactBytesIdenticalClaimed": False,
        },
        "diagnostics": diagnosis,
        "priorProjectionUnaccepted": True,
        "preservedEnumOriginRed": baseline["knownEnumRed"],
        "historical23434GateFeatureAccepted": False,
        "historical23434GateFreeze": baseline["historicalProjectionFullFreeze"],
        "historical23434GateOuter": baseline["historicalProjectionGateOuter"],
        "enumRepair": {
            "adoption": baseline["enumAdoption"],
            "application": baseline["enumApplication"],
            "claimFreeze": baseline["enumClaimFreeze"],
            "claimCheckpoint": baseline["enumClaimCheckpoint"],
            "actualFreeze": baseline["enumActualFreeze"],
            "actualCanonical": baseline["enumActualCanonical"],
            "onlyNativeAndNativeTestChangedAfterExplicitHandoffClaim": True,
        },
        "preservedKnownPropertyRed": baseline["knownPropertyRed"],
        "preservedFirstLinuxFailure": baseline["knownFocusedRed"],
        "preservedStoppedWindowsNoPass": baseline["knownWindowsStopped"],
        "actualOwnedFive": {name: after[name] for name in OWNED},
        "mypy6ExactlyKnown": True,
        "ledger_sha256": gate["ledger_sha256"],
        "validatedInputBytes": {
            str(path.relative_to(ROOT)): {"bytes": len(raw), "sha256": sha(raw)}
            for path, raw in SAVED.items()
        },
        "scope": "Local PAPER configured RiskLimitSet/RiskMethod/eight-control projection custody only. Original/current HF and canonical-format artifact epochs remain explicit. No human/store authentication, fee exchange asof, ready FeeSource/GuardFacts/CeilingSource/current18P/ENTRY/fullR11 claim. Prior REDs/proofs remain unchanged.",
    }
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(receipt, stream, indent=2)
        stream.write("\n")
    print(
        json.dumps(
            {
                "receipt": str(output),
                "sha256": sha(output.read_bytes()),
                "configuredRiskModelProjectionAccepted": True,
                "wholeR11Accepted": False,
                "entryAccepted": False,
                "actualAdditionalPassesEachLeg": additional,
            }
        )
    )


if __name__ == "__main__":
    main()
