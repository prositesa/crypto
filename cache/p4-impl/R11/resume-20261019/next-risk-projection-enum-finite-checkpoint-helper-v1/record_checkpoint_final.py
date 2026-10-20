"""Record verified finite projection progress in the existing HANDOFF and SAME memory.

Root-reviewed cache helper. No tests, product imports, commit, sync or deployment.
All expected shared hashes and all three backups are checked before any shared write.
"""

import argparse
import base64
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import uuid
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
MEMORY = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory")
HANDOFF = "docs/HANDOFF.md"
COMMON = "tests/unit/risk/test_paper_config_source.py::"
NATIVE = "tests/unit/ctl/test_paper_config_wiring.py::"
EXPECTED_HEAD = "a0a30542766e76af4155418ce32f50b1f6b52d60"
ACTUAL_FREEZE = {
    "path": ".cache/p4-impl/R11/resume-20261019/next-risk-projection-actual-freeze-v4.json",
    "sha256": "ac4f9e27003e4e99963a4bfa5ed2bae9158d23d2221ec15fb94ab2522a4117a2",
}
MARKER = "ACTIVE SAME R11 enum-repaired configured-risk projection finite checkpoint"
BOARD_START = b"ACTIVE SAME enum-origin repair2/Codex01a15a21:"
OWNED = (
    "src/trader_domain/paper_config.py",
    "src/trader/risk/paper_config.py",
    "src/trader/admin/ctl/virtual_account.py",
    "tests/unit/risk/test_paper_config_source.py",
    "tests/unit/ctl/test_paper_config_wiring.py",
)
EXPECTED_FIVE = {
    OWNED[0]: "b6073b876d3545d6753a7982540554e6860f28e0410250ee41cd81f1e6708664",
    OWNED[1]: "3e032f5b80d9d8744fb8f78d31b2b2a60270a2df8117160b7c274907e29684dd",
    OWNED[2]: "cc8f40951fb079cf381cf786ee890ce532e9e924a90f7c59457900f2429d0574",
    OWNED[3]: "1748011bc6f45cb72601fa631dcf69a772e42b53a0a079150fc010e61ecd0b1c",
    OWNED[4]: "7dc626a37e4ac80411c97736c9ac08ef82b6c375e7bd4c5e83fea74c84acb9d4",
}
REPAIR_PATHS = (OWNED[2], OWNED[4])
DIAGNOSTIC_BASELINE = {
    "enumActualFreeze": {
        "path": ".cache/p4-impl/R11/resume-20261019/next-risk-projection-actual-freeze-v4.json",
        "bytes": 152468,
        "sha256": "ac4f9e27003e4e99963a4bfa5ed2bae9158d23d2221ec15fb94ab2522a4117a2",
    },
    "enumAdoption": {
        "path": ".cache/p4-impl/R11/resume-20261019/next-risk-projection-enum-root-adoption-v1.json",
        "bytes": 3701,
        "sha256": "33d194cd4a9f0e8d3553c914f0e5126e8a37c46bc2999c38e1a9fe35de91773c",
    },
    "enumApplication": {
        "path": ".cache/p4-impl/R11/resume-20261019/next-risk-projection-application-receipt-v4.json",
        "bytes": 1125,
        "sha256": "ec143531913955f3741a9b2735369824b65a47385bb3f5562d0e0fb5785876bc",
    },
    "expectedDiagnosticHelpers": {
        "owner": {
            "path": ".cache/p4-impl/R11/resume-20261019/next-risk-projection-enum-repair-owner-regression-v1/diagnose_owner_dispatch.py",
            "bytes": 4257,
            "sha256": "d82729b6c78af79f9a58c55e5b07654ec9c6ee82cf6df09c72138e3556da7ae5",
        },
        "property": {
            "path": ".cache/p4-impl/R11/resume-20261019/next-risk-projection-enum-repair-property-regression-v1/diagnose_source_property_dispatch.py",
            "bytes": 7745,
            "sha256": "03c5f4cf8080a95cbf32248d83a59a9561bc85b6c0a03d18d7b7341ed4eab702",
        },
        "enum": {
            "path": ".cache/p4-impl/R11/resume-20261019/next-risk-projection-enum-repair-origin-regression-v1/diagnose_enum_origin_dispatch.py",
            "bytes": 8865,
            "sha256": "85361e52114e44def684bb2cef3033c26d4c2defdde3a3e12f9cce6bebeba5d1",
        },
    },
    "expectedDiagnosticPlans": {
        "owner": {
            "path": ".cache/p4-impl/R11/resume-20261019/next-risk-projection-enum-repair-owner-regression-v1/exclusive-command-plan.json",
            "bytes": 3354,
            "sha256": "835e25ae99be7d08961faad8b8c38d4039b378625bf13263c366aae2a45f7fd2",
        },
        "property": {
            "path": ".cache/p4-impl/R11/resume-20261019/next-risk-projection-enum-repair-property-regression-v1/exclusive-command-plan.json",
            "bytes": 3404,
            "sha256": "4df762d6a935b43e468b0ede2f942ea97446b4c6ef1f25f8491c6ed3abae917e",
        },
        "enum": {
            "path": ".cache/p4-impl/R11/resume-20261019/next-risk-projection-enum-repair-origin-regression-v1/exclusive-command-plan.json",
            "bytes": 3374,
            "sha256": "3638b24a62febbd118f1acbcce76f0d293747ab7de884342d7dd7b7828f9f3fd",
        },
    },
}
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


def inventory_exact(freeze):
    assert len(freeze["files"]) == 945
    for name, meta in freeze["files"].items():
        raw = regular(ROOT / name).read_bytes()
        assert {"bytes": len(raw), "sha256": sha(raw)} == meta, name
    assert git("rev-parse", "HEAD").decode().strip() == EXPECTED_HEAD
    assert git("rev-parse", "origin/main").decode().strip() == EXPECTED_HEAD
    changed = set(git("diff", "--name-only", "HEAD").decode().splitlines())
    assert changed == set(REPAIR_PATHS), changed
    assert set(git("ls-files", "-z").decode().split("\0")) - {""} == set(freeze["files"])


def validate_finite(row, actual):
    assert row["runFreeze"]["path"] == ACTUAL_FREEZE["path"]
    assert row["runFreeze"]["sha256"] == ACTUAL_FREEZE["sha256"]
    freeze = referenced(row["runFreeze"])
    assert freeze == actual
    canonical = flat_canonical(row["canonical"], freeze)
    assert row["canonical"]["sha256"] == actual["canonical_sha256"]
    proof = finite_proof(row["proof"]["path"], row["proof"]["sha256"], freeze, freeze)
    inputs, config = referenced(row["inputs"]), referenced(row["config"])
    launch = referenced(row["launchResult"])
    assert launch["exit"] == 0 and launch["all945BeforeAfterExact"] is True
    assert launch["leg"] == proof["leg"] == inputs["leg"]
    assert launch["config_sha256"] == row["config"]["sha256"]
    assert launch["canonical_sha256"] == row["canonical"]["sha256"]
    assert config["freeze_sha256"] == ACTUAL_FREEZE["sha256"]
    assert config["canonical_sha256"] == row["canonical"]["sha256"]
    assert launch["command"] == config["legs"][proof["leg"]]["command"]
    assert marker(raw_stream(launch["stdout"]), "PAPER-CONFIG-PROOF ") == proof
    raw_stream(launch["stderr"])
    assert proof["inputs_sha256"] == row["inputs"]["sha256"]
    assert proof["canonical_sha256"] == inputs["canonical_sha256"] == row["canonical"]["sha256"]
    assert inputs["canonical"] == canonical
    assert proof["plugin_sha256"] == inputs["plugin_sha256"]
    assert (
        proof["plugin_sha256"] == "f72ccb9c67a21f9f23facc70f7057a296ca414d3a606145afa93c97cfddecc0f"
    )
    assert proof["selected_arguments"] == inputs["selectors"]
    assert proof["deselected"] == inputs["expected_deselection"]
    assert proof["python"].startswith("3.14.")
    return proof


def validate_diagnostic(kind, row, freeze):
    baseline = DIAGNOSTIC_BASELINE
    actual = freeze
    current = freeze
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
    assert differences == {}
    return measured


def checkpoint_note(stamp, windows, linux, evidence_sha):
    windows_count, linux_count = len(windows["collected"]), len(linux["collected"])
    common_count = sum(node.startswith(COMMON) for node in windows["collected"])
    native_count = sum(node.startswith(NATIVE) for node in linux["collected"])
    note = f"""- {MARKER} {stamp}; win-naji/main/Codex01a15a21, SAME original5path claim.
  Actual bounded enum-origin repair2 APPLIED after claim a0a30542/SYNC0;
  nativecc8f4095/nativeTest7dc626a3, other3configured-risk paths unchanged.
  Rootadoption33d194cd/appEC143531/preservation5b34cdb6;
  actual complete945 freezeac4f9e27/flatcanonicalea6bc502, all945 exact beforethisHF.
  Fresh actual Windows{windows_count}PASS/Linux{linux_count}PASS from unique collected IDs/XML,
  exact setup/call/teardown passed phases and rawouter0; no fabricated parameter counts.
  Current common module{common_count}cases/native Linux module{native_count}cases;
  Windows exact recorded known deselection{len(windows["deselected"])}/Linux{len(linux["deselected"])}.
  ALL THREE actual fresh regressions passed: healthyACTIVE/HTTP1/open;
  owner fakeactivation REJECTED/fake0; ContractFamily.value+LimitOrdering.smaller
  and KeyClass.value+ActorKind.value REJECTED/donor0; genuine HUMAN configuredrow.
  Historical aca/5866 fullgate GREEN23434/leg remains FEATUREFALSE:
  actual enum diagnostic1ff4bbc0 donor1+RuntimeACTIVE for BOTH enum properties.
  This is no false actor-label/authentication claim; rawGREEN/RED unchanged.
  Earlier source-propertyREDe534/L540PASS1FAILb15f/WindowsProactor01e2
  raw4294967295 and19dots noPASS remain preserved, no pass credit or relabeling.
  Original f954/b783 metadata-only191b bridge and actual a700/179 propertyrepair
  remain historical; ac4f is actual second native/test repair plus explicitHF claim.
  Only ActorKind/KeyClass ownvalueabsence and original six dispatch slots added;
  existing23native/53test definitions/322assertions exact; appended4loader controls.
  Same actual loader configuredlimits/method/eightcontrols and local origin metadata;
  no policy/default/status/feeasof/current18P/auth actor/ENTRY claim.
  SameRoot7/Book5/tinyU/financialCAS/match[2]<cap_ns/duplicate-first/stickyclose intact.
  Checkpoint input evidence {evidence_sha}; SAME existingHF/board/Claude memory updated.
  NEXT commit exact native/test2+HANDOFF, normalSYNC0, new complete945freeze/flatmap,
  explicit finite-to-fullHF bookkeeping, fresh authoritative R11-PAPER-RISK-PROJECTION
  run0002 and reviewed readerV3; then bounded selectedpublication. Freshgate PENDING.
  FullR11/ENTRY/effective18P/FeeSource/feeage/GuardFacts/Ceilings/recheck/durability INCOMPLETE;
  independent same-loop posthealthygenesis signing-negative/positiveexactABA DEBT.
  Nextguard76af/fieldmap4d69 DESIGNONLY/UNCLAIMED; no newclaim/defaults/LIVE/routerdeploy.

""".encode("utf-8")
    return note, windows_count, linux_count


def shared_original(path, expected):
    assert path.is_file() and not path.is_symlink() and not path.is_junction()
    assert path.resolve(strict=True) == path.absolute()
    raw = path.read_bytes()
    assert sha(raw) == expected, "concurrent or unexpected shared file: " + str(path)
    return raw


def write_exclusive(path, raw):
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    assert path.read_bytes() == raw


def atomic_shared(path, old, new):
    assert path.read_bytes() == old, "concurrent shared update before temporary write"
    temporary = path.with_name(path.name + ".checkpoint-" + uuid.uuid4().hex + ".tmp")
    write_exclusive(temporary, new)
    try:
        assert path.read_bytes() == old, "concurrent shared update immediately before replace"
        os.replace(temporary, path)
        assert path.read_bytes() == new
    finally:
        if temporary.exists():
            temporary.unlink()


def validate_context(evidence, freeze):
    assert freeze["head"] == EXPECTED_HEAD and freeze["count"] == 945
    assert {name: freeze["files"][name]["sha256"] for name in OWNED} == EXPECTED_FIVE
    assert (
        evidence["adoption"]["sha256"]
        == "33d194cd4a9f0e8d3553c914f0e5126e8a37c46bc2999c38e1a9fe35de91773c"
    )
    assert (
        evidence["application"]["sha256"]
        == "ec143531913955f3741a9b2735369824b65a47385bb3f5562d0e0fb5785876bc"
    )
    adoption, application = referenced(evidence["adoption"]), referenced(evidence["application"])
    assert freeze["enumAdoption_sha256"] == evidence["adoption"]["sha256"]
    assert application["adoption"] == evidence["adoption"]
    assert application["freeze"]["sha256"] == ACTUAL_FREEZE["sha256"]
    assert application["canonical"]["sha256"] == freeze["canonical_sha256"]
    assert application["head"] == adoption["head"] == EXPECTED_HEAD
    assert adoption["sameOriginalFivePathClaim"] is True
    claim = referenced(adoption["claimFreeze"])
    assert claim["head"] == EXPECTED_HEAD and set(claim["files"]) == set(freeze["files"])
    assert freeze["claimFreeze_sha256"] == adoption["claimFreeze"]["sha256"]
    assert {
        name for name in claim["files"] if claim["files"][name] != freeze["files"][name]
    } == set(REPAIR_PATHS)
    assert set(application["changedPaths"]) == set(freeze["changedPaths"]) == set(REPAIR_PATHS)
    assert (
        application["actualCandidatesExact"]
        is application["allOldDefinitionsAndAssertionsExact"]
        is True
    )
    assert (
        application["other943ClaimFilesUnchanged"] is freeze["other943ClaimFilesUnchanged"] is True
    )
    assert len(adoption["apply"]) == 2 and {row["target"] for row in adoption["apply"]} == set(
        REPAIR_PATHS
    )
    for row in adoption["apply"]:
        name = row["target"]
        assert row["before"] == claim["files"][name]["sha256"]
        assert {"bytes": row["bytes"], "sha256": row["after"]} == freeze["files"][name]
        saved(row["before_file"], row["before"])
        saved(row["candidate"], row["after"])
    assert (
        adoption["preservation"]["sha256"]
        == "5b34cdb6b41b97a511f8d88d644597f7dea988234ec08e4fe825762a9b4445f9"
    )
    referenced(adoption["preservation"])
    assert evidence["claimCheckpoint"] == adoption["claimCheckpoint"]
    claim_checkpoint = referenced(evidence["claimCheckpoint"])
    assert evidence["knownEnumRed"] == adoption["knownEnumRed"]
    assert (
        evidence["knownEnumRed"]["sha256"]
        == "1ff4bbc0da2556f7e215b7c7ac233a262de98a11c53d27e8945ecd05e2e0f844"
    )
    red = referenced(evidence["knownEnumRed"])
    assert red["featureAccepted"] is False and red["diagnosticGate"]["outerExit"] == 1
    assert (
        red["historicalFullGate"]["verdict"] == "GREEN"
        and red["historicalFullGate"]["featureAccepted"] is False
    )
    assert red["actualDiagnostic"]["any_donor_executed"] is True
    assert len(red["actualDiagnostic"]["attacks"]) == 2
    assert all(
        row["donor_call_count"] == 1 and row["outcome"] == "RETURNED_RUNTIME"
        for row in red["actualDiagnostic"]["attacks"]
    )
    assert (
        evidence["knownPropertyRed"]["sha256"]
        == "e534fd120a6cebea14ebca2d0a1aa943b01859d24ddb59d586c6afc24be84422"
    )
    assert referenced(evidence["knownPropertyRed"])["featureAccepted"] is False
    assert (
        evidence["knownFocusedRed"]["sha256"]
        == "b15f78b5373545e96c54a2d0e92460de336bd94037f6dd5294a0bd1dc49d5684"
    )
    assert referenced(evidence["knownFocusedRed"])["actualOutcome"] == {"passed": 540, "failed": 1}
    assert (
        evidence["knownWindowsStopped"]["sha256"]
        == "01e2d3d6a871834a6665de593c91666eaa442503897fd09848e4f9003a874d88"
    )
    assert referenced(evidence["knownWindowsStopped"])["result"]["exit"] == 4294967295
    aggregate = referenced(evidence["diagnosticAggregate"])
    assert (
        evidence["diagnosticAggregate"]["sha256"]
        == "c418a3f6d8538d62e09e0247c2e2e3642b76664a2078f7b1e3a55304362cc8ed"
    )
    assert (
        aggregate["freeze"]["sha256"] == ACTUAL_FREEZE["sha256"]
        and aggregate["all945CurrentExact"] is True
    )
    assert set(aggregate["diagnostics"]) == {"owner", "property", "enum"}
    for kind, row in evidence["diagnostics"].items():
        assert all(row[key] == aggregate["diagnostics"][kind][key] for key in row)
    return claim_checkpoint


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True)
    parser.add_argument("--evidence-sha", required=True)
    parser.add_argument("--self-sha", required=True)
    parser.add_argument("--expected-handoff-sha", required=True)
    parser.add_argument("--expected-memory-index-sha", required=True)
    parser.add_argument("--expected-project-note-sha", required=True)
    args = parser.parse_args()
    saved(Path(__file__), args.self_sha)
    evidence = document(args.evidence, args.evidence_sha)
    assert evidence["schema"] == "same-r11-enum-repaired-risk-projection-finite-checkpoint-input-v1"
    freeze = referenced(ACTUAL_FREEZE)
    claim_checkpoint = validate_context(evidence, freeze)
    windows = validate_finite(evidence["windows"], freeze)
    linux = validate_finite(evidence["linux"], freeze)
    assert windows["leg"] == "windows" and linux["leg"] == "linux"
    assert evidence["observedCounts"] == {
        "windows": len(windows["collected"]),
        "linux": len(linux["collected"]),
    }
    assert set(evidence["diagnostics"]) == {"owner", "property", "enum"}
    diagnostics = {
        kind: validate_diagnostic(kind, evidence["diagnostics"][kind], freeze)
        for kind in ("owner", "property", "enum")
    }
    inventory_exact(freeze)
    paths = [ROOT / HANDOFF, MEMORY / "MEMORY.md", MEMORY / "project_ai-trader-desktop.md"]
    expected = [
        args.expected_handoff_sha,
        args.expected_memory_index_sha,
        args.expected_project_note_sha,
    ]
    originals = [
        shared_original(path, digest) for path, digest in zip(paths, expected, strict=True)
    ]
    assert expected[0] == freeze["files"][HANDOFF]["sha256"]
    claim_after = {Path(row["path"]): row["after"] for row in claim_checkpoint["files"]}
    assert len(claim_after) == 3
    assert expected == [claim_after[path] for path in paths]
    assert all(MARKER.encode("utf-8") not in old for old in originals)
    stamp = datetime.now(timezone.utc).isoformat()
    note, windows_count, linux_count = checkpoint_note(stamp, windows, linux, args.evidence_sha)
    old = originals[0]
    now_start = old.index(b"\n## Now (")
    now_end = old.index(b"\n", now_start + 1)
    assert old.count(b"\n## Now (") == 1
    new_hf = old[: now_end + 1] + b"\n" + note + old[now_end + 1 :]
    rows = [line for line in new_hf.splitlines(keepends=True) if line.startswith(b"| P4 chunk B ")]
    assert len(rows) == 1 and rows[0].count(BOARD_START) == 1
    line = rows[0]
    start = line.index(BOARD_START)
    end = line.index(b" SAME R11:", start)
    replacement = (
        f"ACTIVE SAME enum-origin repair2APPLIED/Codex01a15a21: "
        f"fresh Windows{windows_count}PASS/Linux{linux_count}PASS+three actualHTTP regressions "
        "REJECTED/fake0/donor0; oldenumRED1ff4+historical23434GREENfeaturefalse+"
        "e534/L540FAIL/stoppedWnoPASS preserved; newfullgate run2+readerV3+"
        "selectedpublication NEXT; fullR11/ENTRY INCOMPLETE;"
    ).encode("utf-8")
    updated_line = line[:start] + replacement + line[end:]
    assert new_hf.count(line) == 1
    new_hf = new_hf.replace(line, updated_line, 1)
    updates = [new_hf]
    for raw in originals[1:]:
        position = raw.index(b"CURRENT ")
        prefix = f"CURRENT {stamp} SAME enum-repaired riskprojection finitecheckpoint; freshfullgateNEXT.\n".encode(
            "utf-8"
        )
        updates.append(raw[:position] + prefix + note + raw[position:])
    receipt_path = HERE.parent / "next-risk-projection-enum-finite-checkpoint-v1.json"
    assert not receipt_path.exists()
    backup = HERE / ("before-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    backup.mkdir(exist_ok=False)
    records = []
    backup_names = ["HANDOFF.md", "memory-MEMORY.md", "memory-project_ai-trader-desktop.md"]
    for path, raw, name in zip(paths, originals, backup_names, strict=True):
        write_exclusive(backup / name, raw)
        records.append(
            {
                "path": str(path),
                "before": sha(raw),
                "after": sha(updates[len(records)]),
                "backup": str(backup / name),
            }
        )
    write_exclusive(
        backup / "before-manifest.json", (json.dumps(records, indent=2) + "\n").encode()
    )
    assert all(path.read_bytes() == old for path, old in zip(paths, originals, strict=True))
    inventory_exact(freeze)
    assert all(path.read_bytes() == raw for path, raw in SAVED.items())
    completed = []
    try:
        for path, old, new in zip(paths, originals, updates, strict=True):
            assert all(
                p.read_bytes() == (updates[i] if i < len(completed) else originals[i])
                for i, p in enumerate(paths)
            ), "concurrent shared update"
            atomic_shared(path, old, new)
            completed.append(str(path))
            write_exclusive(
                backup / ("progress-" + str(len(completed)) + ".json"),
                (json.dumps({"completed": completed}) + "\n").encode(),
            )
    except BaseException as error:
        write_exclusive(
            backup / "failure.json",
            (
                json.dumps(
                    {
                        "completed": completed,
                        "errorType": type(error).__name__,
                        "manualRecoveryRequired": True,
                    }
                )
                + "\n"
            ).encode(),
        )
        raise
    assert all(path.read_bytes() == new for path, new in zip(paths, updates, strict=True))
    for path, raw in SAVED.items():
        assert path.read_bytes() == raw
    assert all(
        sha((ROOT / name).read_bytes()) == meta["sha256"]
        for name, meta in freeze["files"].items()
        if name != HANDOFF
    )
    receipt = {
        "schema": "same-r11-risk-projection-finite-checkpoint-v1",
        "at": stamp,
        "head": EXPECTED_HEAD,
        "files": records,
        "backupDirectory": str(backup),
        "helper_sha256": args.self_sha,
        "evidence_sha256": args.evidence_sha,
        "actualFreeze": ACTUAL_FREEZE,
        "enumRepairAdoption": evidence["adoption"],
        "knownEnumRed": evidence["knownEnumRed"],
        "historical23434GateFeatureAccepted": False,
        "actualRepairSourcePaths": list(REPAIR_PATHS),
        "windows": evidence["windows"],
        "linux": evidence["linux"],
        "diagnostics": evidence["diagnostics"],
        "actualWindowsCases": windows_count,
        "actualLinuxCases": linux_count,
        "all945ExactBeforeLateBookkeeping": True,
        "all944NonHandoffUnchanged": True,
        "sourceFiveUnchanged": True,
        "featureAccepted": False,
        "wholeR11Accepted": False,
        "entryAccepted": False,
        "afterHandoffSha256": sha(updates[0]),
        "next": "commit native/test2+HANDOFF; normalSYNC0; new945freeze; bookkeeping generator; authoritative R11-PAPER-RISK-PROJECTION fullgate run2; readerV3; selectedpublication",
    }
    write_exclusive(receipt_path, (json.dumps(receipt, indent=2) + "\n").encode())
    print(
        json.dumps(
            {
                "receipt": str(receipt_path),
                "sha256": sha(receipt_path.read_bytes()),
                "backup": str(backup),
                "featureAccepted": False,
                "wholeR11Accepted": False,
            }
        )
    )


if __name__ == "__main__":
    main()
