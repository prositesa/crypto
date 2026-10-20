"""Historical-only ledger evidence with one pinned, committed HANDOFF bookkeeping delta."""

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
    changed = "docs/HANDOFF.md"
    claim = BOOKKEEPING
    assert claim["schema"] == "same-r11-owner-dispatch-claim-v1"
    assert claim["head"] == freeze["head"]
    assert claim["all945ExactBeforeBookkeeping"] is True
    assert claim["sourceEdits"] == 0 and claim["featureAccepted"] is False
    assert claim["knownRed"] == KNOWN_RED_SHA
    row = next(item for item in claim["files"] if Path(item["path"]) == ROOT / changed)
    assert row["before"] == expected[changed]["sha256"]
    assert row["after"] != row["before"]
    historical_raw = git("show", freeze["head"] + ":" + changed)
    assert {"bytes": len(historical_raw), "sha256": sha(historical_raw)} == expected[changed]
    after = {}
    for name, prior in expected.items():
        raw = regular(ROOT / name).read_bytes()
        after[name] = {"bytes": len(raw), "sha256": sha(raw)}
        if name == changed:
            assert after[name]["sha256"] == row["after"]
        elif after[name] != prior:
            raise ValueError("frozen protected source differs: " + name)
    assert git("rev-parse", "HEAD").decode().strip() == BOOKKEEPING_HEAD
    assert git("diff", "--name-only", freeze["head"], BOOKKEEPING_HEAD).decode().splitlines() == [
        changed
    ]
    assert git("show", BOOKKEEPING_HEAD + ":" + changed) == regular(ROOT / changed).read_bytes()
    if git("status", "--porcelain"):
        raise ValueError("tracked/untracked working tree not clean")
    paths = {name for name in git("ls-files", "-z").decode().split("\0") if name}
    historical_paths = {
        name
        for name in git("ls-tree", "-r", "--name-only", "-z", freeze["head"]).decode().split("\0")
        if name
    }
    assert paths == historical_paths == set(expected)
    return after


def finite_proof(path, digest, freeze):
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
    for name in OWNED:
        if proof["source_after"][name] != freeze["files"][name]["sha256"]:
            raise ValueError("finite packet belongs to different source8")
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("historical",), required=True)
    for name in ("freeze", "finite-windows", "finite-linux", "known-red"):
        parser.add_argument("--" + name, required=True)
        parser.add_argument("--" + name + "-sha", required=True)
    parser.add_argument("--bookkeeping", required=True)
    parser.add_argument("--bookkeeping-sha", required=True)
    parser.add_argument("--bookkeeping-head", required=True)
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
    global BOOKKEEPING, BOOKKEEPING_HEAD, KNOWN_RED_SHA
    BOOKKEEPING = document(args.bookkeeping, args.bookkeeping_sha)
    BOOKKEEPING_HEAD = args.bookkeeping_head
    KNOWN_RED_SHA = args.known_red_sha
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
    windows = finite_proof(args.finite_windows, args.finite_windows_sha, freeze)
    linux = finite_proof(args.finite_linux, args.finite_linux_sha, freeze)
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
        fixes = regression["sourceFixPins"]
        assert set(fixes) == set(baseline["knownBadFixPins"])
        for name, pin in fixes.items():
            assert pin == freeze["files"][name]
            assert pin["sha256"] != baseline["knownBadFixPins"][name]["sha256"]
        fresh = regression["freshNativeRegressionCaseIds"]
        assert fresh and len(fresh) == len(set(fresh))
        assert all(node in native and node not in baseline["oldNativeCaseIds"] for node in fresh)
        assert all(
            proof.get("pytest_rootpath") == proof["runtime_root"] for proof in (windows, linux)
        )
        regression_metadata = {
            "path": str(regular(args.regression)),
            "sha256": args.regression_sha,
            "actualFreshCases": fresh,
            "sourceFixPins": fixes,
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
        "schema": "same-r11-paper-config-full-gate-historical-review-v3",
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
        "historical945AtGateHeadExact": True,
        "current944ProtectedBeforeAfterExact": True,
        "current945BeforeAfterExact": True,
        "bookkeepingHead": BOOKKEEPING_HEAD,
        "bookkeepingClaimSha256": args.bookkeeping_sha,
        "historicalHandoff": freeze["files"]["docs/HANDOFF.md"],
        "currentClaimedHandoff": after["docs/HANDOFF.md"],
        "mypy6ExactlyKnown": True,
        "ledger_sha256": gate["ledger_sha256"],
        "source8": {name: after[name] for name in OWNED},
        "regression": regression_metadata,
        "validatedInputBytes": {
            str(path.relative_to(ROOT)): {"bytes": len(value), "sha256": sha(value)}
            for path, value in SAVED.items()
        },
        "scope": "Finite configured-model custody evidence only. Historical GREEN never resolves actual owner-dispatch RED. Full R11/ENTRY/FeeSource remain incomplete.",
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
