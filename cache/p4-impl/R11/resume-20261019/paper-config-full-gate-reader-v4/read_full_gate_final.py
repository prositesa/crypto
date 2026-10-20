"""Versioned read-only gate provenance; historical GREEN cannot accept known-RED custody."""

import argparse
import ast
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
BASELINE_PINS_SHA = "64a6f995325852942741f507fa6d6da95fcb5b4a797bf93fdb7bf685767220ca"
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
OWNED = (
    "src/trader/risk/memory_store.py",
    "src/trader/risk/virtual_account.py",
    "src/trader/admin/ctl/virtual_account.py",
    "src/trader_domain/paper_config.py",
    "src/trader/risk/paper_config.py",
    "tests/unit/risk/test_paper_config_source.py",
    "tests/unit/ctl/test_paper_config_wiring.py",
    "tests/unit/ctl/test_virtual_account_wiring.py",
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


NATIVE_TEST = "tests/unit/ctl/test_paper_config_wiring.py"
HANDOFF = "docs/HANDOFF.md"


def referenced(row):
    return document(row["path"], row["sha256"])


def sha_files(freeze):
    files = freeze["files"]
    assert len(files) == 945
    return {name: pin["sha256"] for name, pin in files.items()}


def verify_test_body_amendment(amendment):
    before_ref, after_ref = amendment["before_file"], amendment["after_file"]
    assert before_ref["sha256"] == amendment["before_sha256"]
    assert after_ref["sha256"] == amendment["after_sha256"]
    before = saved(before_ref["path"], before_ref["sha256"]).decode("utf-8")
    after = saved(after_ref["path"], after_ref["sha256"]).decode("utf-8")
    left, right = ast.parse(before), ast.parse(after)
    function = amendment["changed_function"]
    kinds = (ast.FunctionDef, ast.AsyncFunctionDef)
    old_functions = {node.name: node for node in left.body if isinstance(node, kinds)}
    new_functions = {node.name: node for node in right.body if isinstance(node, kinds)}
    assert set(old_functions) == set(new_functions)
    assert function in old_functions and function.startswith("test_")
    assert "_args" in old_functions and function != "_args"
    for name, node in old_functions.items():
        if name != function:
            assert ast.get_source_segment(before, node) == ast.get_source_segment(
                after, new_functions[name]
            ), name
    old_function, new_function = old_functions[function], new_functions[function]
    assert ast.dump(old_function) != ast.dump(new_function)
    old_function.body, new_function.body = [], []
    # Only this body may differ: signatures/decorators/type parameters, globals,
    # imports/classes and every other function remain unchanged.
    assert ast.dump(left) == ast.dump(right)


def epoch_context(args, freeze):
    amendment = document(args.windows_amendment, args.windows_amendment_sha)
    bookkeeping = document(args.finite_bookkeeping, args.finite_bookkeeping_sha)
    assert amendment["schema"] == "same-r11-windows-unexecuted-native-test-amendment-v1"
    assert amendment["path"] == NATIVE_TEST
    assert amendment["windows_proof_sha256"] == args.finite_windows_sha
    assert amendment["before_sha256"] != amendment["after_sha256"]
    old_freeze = referenced(amendment["before_freeze"])
    finite_freeze = referenced(amendment["finite_freeze"])
    old, finite, current = sha_files(old_freeze), sha_files(finite_freeze), sha_files(freeze)
    assert set(old) == set(finite) == set(current)
    assert old[NATIVE_TEST] == amendment["before_sha256"]
    assert finite[NATIVE_TEST] == current[NATIVE_TEST] == amendment["after_sha256"]
    assert {name for name in old if old[name] != finite[name]} == {NATIVE_TEST}
    assert {name for name in finite if finite[name] != current[name]} <= {HANDOFF}
    assert {name for name in old if old[name] != current[name]} <= {NATIVE_TEST, HANDOFF}
    verify_test_body_amendment(amendment)
    audit = referenced(amendment["source_reference_audit"])
    assert audit["schema"] == "same-r11-amended-native-test-reference-audit-v1"
    assert audit["freeze_sha256"] == amendment["finite_freeze"]["sha256"]
    assert audit["target_path"] == audit["excluded_path"] == NATIVE_TEST
    assert audit["changed_function"] == amendment["changed_function"]
    assert audit["roots"] == ["src", "tests"] and audit["completed"] is True
    assert audit["direct_reference_matches"] == []
    assert bookkeeping["schema"] == "same-r11-finite-handoff-bookkeeping-v1"
    assert bookkeeping["path"] == HANDOFF
    assert bookkeeping["full_freeze_sha256"] == args.freeze_sha
    assert bookkeeping["windows_proof_sha256"] == args.finite_windows_sha
    assert bookkeeping["linux_proof_sha256"] == args.finite_linux_sha
    assert bookkeeping["windows_before_sha256"] == old[HANDOFF]
    assert bookkeeping["linux_before_sha256"] == finite[HANDOFF]
    assert bookkeeping["after_sha256"] == current[HANDOFF]
    return {
        "amendment": amendment,
        "bookkeeping": bookkeeping,
        "windows_freeze": old_freeze,
        "linux_freeze": finite_freeze,
        "windows_current_exact_files": sum(old[name] == current[name] for name in old),
        "linux_current_exact_files": sum(finite[name] == current[name] for name in finite),
        "windows_differences": {
            name: {"historical": old[name], "current": current[name]}
            for name in old
            if old[name] != current[name]
        },
        "linux_differences": {
            name: {"historical": finite[name], "current": current[name]}
            for name in finite
            if finite[name] != current[name]
        },
    }


def verify_original_run(proof, run_freeze):
    expected = sha_files(run_freeze)
    for key in ("source_after", "runtime_after"):
        assert set(proof[key]) == set(expected)
        assert proof[key] == expected
    # The pinned original plugin validates its initial945 inventories before
    # collection, then records post-run maps and immutable-input checks. No
    # original proof/hash/XML is rewritten for the later test/HF epochs.


def verify_windows_applicability(proof, amendment):
    target_module = NATIVE_TEST.removesuffix(".py").replace("/", ".")
    for key in ("selected_arguments", "collected", "deselected"):
        assert not any(node.split("::", 1)[0] == NATIVE_TEST for node in proof[key])
    for group in ("production", "auxiliary", "test_modules"):
        assert target_module not in proof[group]
        for imported in proof[group].values():
            assert not imported["path"].replace("\\", "/").endswith("/" + NATIVE_TEST)
    assert not any(
        node.split("::", 1)[-1].split("[", 1)[0] == amendment["changed_function"]
        for node in proof["collected"]
    )
    # Recorded origin maps are not full sys.modules or an import-history trace.
    # Applicability rests on these observed maps/IDs plus the separately pinned
    # direct-reference source audit and exact body-only AST/other-function proof.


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


def verify_diagnostic(evidence_ref, epochs, freeze, known_red_sha):
    evidence = referenced(evidence_ref)
    assert evidence["outerExit"] == 0 and evidence["knownRedSha256"] == known_red_sha
    old = epochs["windows_freeze"]
    assert evidence["freeze_sha256"] == epochs["amendment"]["before_freeze"]["sha256"]
    diagnostic = evidence["actualDiagnostic"]
    assert diagnostic["freeze_sha256"] == evidence["freeze_sha256"]
    assert diagnostic["all945SourceAndRuntimeBeforeAfterExact"] is True
    assert diagnostic["control_availability"] == "ACTIVE"
    assert diagnostic["attack_outcome"] == "REJECTED" and diagnostic["fake_activation_calls"] == 0
    assert (
        diagnostic["actual_control_http_requests"] == diagnostic["actual_attack_http_requests"] == 1
    )
    assert diagnostic["transport_closed"] is False
    native = "src/trader/admin/ctl/virtual_account.py"
    risk = "src/trader/risk/paper_config.py"
    assert diagnostic["native_sha256"] == old["files"][native]["sha256"]
    assert diagnostic["native_origin"] == "/work/" + native
    assert all(old["files"][name] == freeze["files"][name] for name in (native, risk))
    directory = Path(evidence["gate"]["directory"])
    summary = document(directory / "summary.json", evidence["gate"]["summary_sha256"])
    log = saved(directory / "run.log", evidence["gate"]["runLog_sha256"])
    assert summary["verdict"] == "GREEN" and not summary["findings"]
    assert summary["head"] == evidence["gate"]["head"] == old["head"]
    assert all(summary["steps"][name]["exit"] == 0 for name in ("snapshot", "install", "run"))
    prefix = "OWNER-DISPATCH-DIAGNOSTIC "
    markers = [
        line[len(prefix) :] for line in log.decode("utf-8").splitlines() if line.startswith(prefix)
    ]
    assert len(markers) == 1 and json.loads(markers[0]) == diagnostic
    return {
        "path": str(regular(evidence_ref["path"])),
        "sha256": evidence_ref["sha256"],
        "original945FreezeSha256": evidence["freeze_sha256"],
        "currentProduction2Exact": True,
        "argsAndModuleMetadataUnchanged": True,
        "noCurrent945EpochClaim": True,
        "basis": "Actual original diagnostic plus unchanged production2/_args/module metadata; only one unrelated test body and HANDOFF changed later.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("accept",), required=True)
    for name in ("freeze", "finite-windows", "finite-linux", "known-red"):
        parser.add_argument("--" + name, required=True)
        parser.add_argument("--" + name + "-sha", required=True)
    parser.add_argument("--windows-amendment", required=True)
    parser.add_argument("--windows-amendment-sha", required=True)
    parser.add_argument("--finite-bookkeeping", required=True)
    parser.add_argument("--finite-bookkeeping-sha", required=True)
    parser.add_argument("--gate-dir", required=True)
    parser.add_argument("--regression")
    parser.add_argument("--regression-sha")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    own_raw = saved(Path(__file__))
    baseline = document(HERE / "baseline-pins.json", BASELINE_PINS_SHA)
    old_raw = {
        name: saved(ROOT / baseline["directory"] / name, pin["sha256"])
        for name, pin in baseline["files"].items()
    }
    prior = json.loads(old_raw["summary.json"])
    assert prior["verdict"] == "GREEN" and not prior["findings"]
    baseline_counts = {"collect": 3, "failed": 5, "passed": 23265, "skipped": 115}
    assert all(prior["counts"][leg] == baseline_counts for leg in ("pytest-A", "pytest-B"))
    freeze = document(args.freeze, args.freeze_sha)
    red = document(args.known_red, args.known_red_sha)
    assert args.known_red_sha == baseline["knownRedSha256"]
    assert red["head"] == baseline["knownBadHead"]
    assert red["gate"]["verdict"] == "RED"
    assert red["actualDiagnostic"]["fake_activation_calls"] > 0
    assert red["actualDiagnostic"]["attack_outcome"] == "RETURNED_RUNTIME"
    assert freeze["head"] and freeze["source8StillExact"]
    epochs = epoch_context(args, freeze)
    before = inventory(freeze)
    gate_dir = Path(args.gate_dir)
    if not gate_dir.is_absolute():
        gate_dir = ROOT / gate_dir
    assert gate_dir.resolve(strict=True) == gate_dir.absolute()
    assert gate_dir.is_relative_to(ROOT / ".cache" / "linux-gate")
    raw = {name: saved(gate_dir / name) for name in RAW_NAMES}
    gate = json.loads(raw["summary.json"])
    assert gate["verdict"] == "GREEN" and not gate["findings"]
    assert gate["head"] == freeze["head"]
    assert gate["label"] == gate_dir.parent.name and gate["run"] == gate_dir.name
    assert (
        gate["ledger_sha256"]
        == prior["ledger_sha256"]
        == freeze["files"]["scripts/linux_ledger.json"]["sha256"]
    )
    assert gate["baseline_sha256"] == prior["baseline_sha256"]
    assert gate["image"] == prior["image"]
    assert (
        gate["locks"]
        == prior["locks"]
        == {name: freeze["files"][name]["sha256"] for name in prior["locks"]}
    )
    windows = finite_proof(
        args.finite_windows, args.finite_windows_sha, freeze, epochs["windows_freeze"]
    )
    verify_windows_applicability(windows, epochs["amendment"])
    linux = finite_proof(args.finite_linux, args.finite_linux_sha, freeze, epochs["linux_freeze"])
    common_w = {node for node in windows["collected"] if node.startswith(COMMON)}
    common_l = {node for node in linux["collected"] if node.startswith(COMMON)}
    native = {node for node in linux["collected"] if node.startswith(NATIVE)}
    assert common_w == common_l and common_w and native
    debt = "tests/unit/risk/test_memory_store.py::test_actual_minimal_exit_bypasses_entry_lease_and_nonterminating_hold_projection"
    assert windows["deselected"] == [debt] and linux["deselected"] == []
    assert not any(node.startswith(NATIVE) for node in windows["collected"])
    additional = len(common_w) + len(native)
    for leg in ("pytest-A", "pytest-B"):
        expected = {**prior["counts"][leg], "passed": prior["counts"][leg]["passed"] + additional}
        assert gate["counts"][leg] == expected
    tools, old_tools = result(raw["tools.log"]), result(old_raw["tools.log"])
    assert set(tools["steps"]) == set(old_tools["steps"])
    assert tools["steps"]["mypy"]["exit"] == old_tools["steps"]["mypy"]["exit"] == 1
    assert tools["steps"]["mypy"]["errors"] == old_tools["steps"]["mypy"]["errors"]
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
    evidence = json.loads(raw["failures.json"])
    for item in (ledger, evidence):
        assert all(item[key] == gate[key] for key in ("head", "label", "run"))
    assert all(ledger[key] == old_ledger[key] for key in ("format", "pytest", "mypy", "skips"))
    assert signatures(evidence["failures"], True) == signatures(failures, True)
    assert signatures(evidence["failures"], True) == signatures(
        json.loads(old_raw["failures.json"])["failures"], True
    )
    feature_accepted = False
    regression_metadata = None
    if args.mode == "historical":
        assert freeze["head"] == baseline["knownBadHead"]
        feature_status = "HISTORICAL_GATE_ONLY_KNOWN_REAL_FEATURE_RED"
    else:
        if not args.regression or not args.regression_sha:
            raise ValueError("fresh pinned post-fix regression evidence required")
        regression = document(args.regression, args.regression_sha)
        assert regression["schema"] == "same-r11-dispatch-regression-acceptance-v1"
        assert freeze["head"] != baseline["knownBadHead"]
        assert regression["head"] == freeze["head"]
        assert regression["resolvesKnownRedSha256"] == args.known_red_sha
        assert regression["freezeSha256"] == args.freeze_sha
        assert regression["finiteWindowsProofSha256"] == args.finite_windows_sha
        assert regression["finiteLinuxProofSha256"] == args.finite_linux_sha
        assert regression["testAmendmentSha256"] == args.windows_amendment_sha
        diagnostic_metadata = verify_diagnostic(
            regression["diagnosticEvidence"], epochs, freeze, args.known_red_sha
        )
        fixes = regression["sourceFixPins"]
        assert set(fixes) == set(baseline["knownBadFixPins"])
        for name, pin in fixes.items():
            assert pin == freeze["files"][name]
            assert pin["sha256"] != baseline["knownBadFixPins"][name]["sha256"]
        fresh = regression["freshNativeRegressionCaseIds"]
        assert fresh and len(fresh) == len(set(fresh))
        assert set(fresh) == native - set(baseline["oldNativeCaseIds"])
        assert all(
            proof.get("pytest_rootpath") == proof["runtime_root"] for proof in (windows, linux)
        )
        regression_metadata = {
            "path": str(regular(args.regression)),
            "sha256": args.regression_sha,
            "actualFreshCases": fresh,
            "sourceFixPins": fixes,
            "diagnostic": diagnostic_metadata,
        }
        feature_accepted = True
        feature_status = "FRESH_DISPATCH_REGRESSION_AND_LEDGER_GATE_VERIFIED_FINITE_SCOPE"
    after = inventory(freeze)
    assert before == after
    for path, original in SAVED.items():
        assert path.read_bytes() == original, str(path)
    output = Path(args.out)
    if not output.is_absolute():
        output = ROOT / output
    assert (
        output.is_relative_to(ROOT / ".cache")
        and output.parent.resolve(strict=True) == output.parent.absolute()
    )
    receipt = {
        "schema": "same-r11-paper-config-full-gate-review-v4",
        "at": datetime.now(timezone.utc).isoformat(),
        "mode": args.mode,
        "status": feature_status,
        "gateLedgerAccepted": True,
        "featureAccepted": feature_accepted,
        "wholeR11Accepted": False,
        "entryAccepted": False,
        "head": freeze["head"],
        "helper_sha256": sha(own_raw),
        "freeze_sha256": args.freeze_sha,
        "knownRedSha256": args.known_red_sha,
        "counts": gate["counts"],
        "actualFiniteCommonCases": len(common_w),
        "actualFiniteNativeCases": len(native),
        "actualAdditionalPassesEachLeg": additional,
        "all945BeforeAfterCurrentExact": False,
        "current945BeforeAfterExact": True,
        "windowsOriginal945RunExact": True,
        "linuxOriginal945RunExact": True,
        "windowsCurrentExactFileCount": epochs["windows_current_exact_files"],
        "linuxCurrentExactFileCount": epochs["linux_current_exact_files"],
        "windowsHistoricalToCurrentDifferences": epochs["windows_differences"],
        "linuxHistoricalToCurrentDifferences": epochs["linux_differences"],
        "windowsAmendmentSha256": args.windows_amendment_sha,
        "finiteBookkeepingSha256": args.finite_bookkeeping_sha,
        "windowsApplicabilityBasis": "Absent recorded maps/selectors/IDs plus pinned direct source audit and exact one-test-body amendment; not full sys.modules/import-history absence.",
        "mypy6ExactlyKnown": True,
        "ledger_sha256": gate["ledger_sha256"],
        "source8": {name: after[name] for name in OWNED},
        "regression": regression_metadata,
        "validatedInputBytes": {
            str(path.relative_to(ROOT)): {"bytes": len(value), "sha256": sha(value)}
            for path, value in SAVED.items()
        },
        "scope": "Finite configured-model custody evidence only, with explicit original Windows test-body and late HANDOFF epochs. Original proof945/XML are preserved. Full R11/ENTRY/FeeSource remain incomplete.",
    }
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(receipt, stream, indent=2)
        stream.write("\n")
    print(
        json.dumps(
            {
                "receipt": str(output),
                "mode": args.mode,
                "gateLedgerAccepted": True,
                "featureAccepted": feature_accepted,
                "counts": gate["counts"],
                "additionalPassesEachLeg": additional,
            }
        )
    )


if __name__ == "__main__":
    main()
