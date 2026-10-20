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
EXPECTED_HEAD = "8c80da5fa15ba322b9a4a87b59682dd424935c98"
ACTUAL_FREEZE = {
    "path": ".cache/p4-impl/R11/resume-20261019/next-risk-projection-actual-freeze-v3.json",
    "sha256": "a70007a472e1a2f04e12e1062c01573c4929992be1d50f3ca6e9a30509c2c8ca",
}
MARKER = "ACTIVE SAME R11 configured-risk projection finite checkpoint"
BOARD_START = b"ACTIVE SAME configured-risk projection5claimedpaths/Codex01a15a21:"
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
    OWNED[2]: "e73c9158c32f878df85d04a89b5310a1dfc673600f2eca2ddef0bf70e82e79a5",
    OWNED[3]: "1748011bc6f45cb72601fa631dcf69a772e42b53a0a079150fc010e61ecd0b1c",
    OWNED[4]: "954ca7d47947bfd6b0127d53aba4e494f8358964b0f14f07c08980bb7d4633ea",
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
    assert changed == set(OWNED), changed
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
    expected_helpers = {
        "owner": "9c1361a19ff8d9d3b43698ace6ca4a477eb54d0753ef819d2a2c338bbdbabdaf",
        "property": "a33efe324d9346929e3be85135ac8488a8602f0097c97433f58f95d3b9aa4b65",
    }
    assert row["helper"]["sha256"] == expected_helpers[kind]
    raw_stream(row["helper"])
    assert row["freeze"]["path"] == ACTUAL_FREEZE["path"]
    assert row["freeze"]["sha256"] == ACTUAL_FREEZE["sha256"]
    outer, summary = referenced(row["outerExecution"]), referenced(row["summary"])
    assert outer["exit_code"] == 0 and outer["all945BeforeAfterExact"] is True
    assert outer["freeze_sha256"] == ACTUAL_FREEZE["sha256"]
    stdout, stderr = raw_stream(row["stdout"]), raw_stream(row["stderr"])
    assert sha(stdout) == outer["stdout_sha256"] and sha(stderr) == outer["stderr_sha256"]
    assert summary["verdict"] == "GREEN" and not summary["findings"]
    label = (
        "R11-PAPER-RISK-PROJECTION-"
        + {"owner": "OWNER-DISPATCH-REGRESSION", "property": "SOURCE-PROPERTY-REGRESSION"}[kind]
    )
    assert summary["label"] == label and summary["head"] == freeze["head"]
    assert all(summary["steps"][key]["exit"] == 0 for key in ("snapshot", "install", "run"))
    prefix = {"owner": "OWNER-DISPATCH-DIAGNOSTIC ", "property": "SOURCE-PROPERTY-DIAGNOSTIC "}[
        kind
    ]
    value = marker(raw_stream(row["runLog"]), prefix)
    assert marker(stdout, prefix) == value
    assert value["freeze_sha256"] == ACTUAL_FREEZE["sha256"]
    assert value["all945SourceAndRuntimeBeforeAfterExact"] is True
    assert value["native_origin"] == "/work/src/trader/admin/ctl/virtual_account.py"
    assert value["native_sha256"] == EXPECTED_FIVE[OWNED[2]]
    if kind == "owner":
        assert value["control_availability"] == "ACTIVE"
        assert value["attack_outcome"] == "REJECTED" and value["fake_activation_calls"] == 0
        assert value["actual_control_http_requests"] == value["actual_attack_http_requests"] == 1
        assert value["transport_closed"] is False
    else:
        assert value["healthy_control"]["configuration_availability"] == "ACTIVE"
        assert value["healthy_control"]["actual_http_requests"] == 1
        attacks = value["attacks"]
        assert len(attacks) == 2 and {case["target"] for case in attacks} == {
            "ContractFamily.value",
            "LimitOrdering.smaller",
        }
        assert value["any_donor_executed"] is False
        for case in attacks:
            assert case["outcome"] == "REJECTED" and case["donor_call_count"] == 0
            assert case["donor_calls"] == [] and case["actual_http_requests"] == 1
            assert case["transport_closed"] is False
            assert case["original_class_namespace_restored"] is True
    return value


def checkpoint_note(stamp, windows, linux, evidence_sha):
    wc = len(windows["collected"])
    lc = len(linux["collected"])
    common_w = {node for node in windows["collected"] if node.startswith(COMMON)}
    common_l = {node for node in linux["collected"] if node.startswith(COMMON)}
    native = {node for node in linux["collected"] if node.startswith(NATIVE)}
    assert common_w == common_l and common_w and native
    assert not any(node.startswith(NATIVE) for node in windows["collected"])
    lines = [
        f"- {MARKER} {stamp}; win-naji/main/Codex01a15a21.",
        "  SAME 8c80da5f claim after normalSYNC0; actual full5 applied plus bounded repair2.",
        "  Rootadoption179b00df/app6998c259; actual945 freeze a70007a4/flatcanonical2af823aa.",
        "  Final domainb6073b87/risk3e032f5b/nativee73c9158/common1748011b/nativeTest954ca7d4.",
        f"  Fresh actual Windows{wc}PASS/Linux{lc}PASS; counts from unique collected IDs/XML/",
        "  exact passed setup/call/teardown phases, outer0 and immutable945 maps.",
        f"  Actual commonmodule{len(common_w)}cases/nativeLinuxmodule{len(native)}cases;",
        f"  deselected Windows{len(windows['deselected'])}/Linux{len(linux['deselected'])} exact recorded IDs.",
        "  Both fresh actualHTTP regressions: healthyACTIVE; owner fakeactivation0/REJECTED;",
        "  ContractFamily.value and LimitOrdering.smaller REJECTED/donor0, borrowed transportsopen.",
        "  Original b783 source-property diagnostic genuineRED e534fd12 had donor1 plus",
        "  RuntimeACTIVE for both attacks. New guards fence ordinary project class value/",
        "  LimitOrdering slots and original fixed ordering-field identities before factories.",
        "  Original Linux540PASS/1FAIL b15f78b5 preserved: new historical test globally",
        "  patched BaseModel and hit old ClockOffsetPolicy copier. Only that new branch",
        "  narrowed to RISK _Limits.model_validate; sameID/no-donor/history assertions retained.",
        "  Original Windows Proactor stall01e2d3d6 ended raw4294967295; 19dots are NOT",
        "  passing counts. All945 unchanged; no PASS credit. New runs are separate evidence.",
        "  Original f954 fullmetadata and b783 flatcanonical are equal945 source maps via",
        "  explicit191b9e4a correction; a700 is actual repair2, NOT metadata-only or equalb783.",
        "  Same actual build_settings result supplies seed/fees/configuredlimits/method/8controls.",
        "  Typed origins/USER_SET are declared local metadata, not human/store authentication.",
        "  No defaults/limits changed; method3s remains distinct from execution5s.",
        "  Required Load12 risk_selection retained independently with fixed original inner",
        "  slots/model dictionaries; held raw historical clones use no current risk factories.",
        "  V13 owner dispatch/rawdict finalizer and original7ownerfields preserved.",
        "  SameRoot7/Book5, tiny finalU, financialCAS, match[2]<cap_ns, duplicate-first/stickyclose.",
        f"  Finite checkpoint input evidence {evidence_sha}; all preexisting RED/raw proofs retained.",
        "  NEXT commit source5+HANDOFF checkpoint, normalSYNC0, new complete945 freeze/flatmap,",
        "  bookkeeping generator, authoritative full gate --label R11-PAPER-RISK-PROJECTION,",
        "  fresh readerV2 exact readback and selected source/cache/SAME2 publication.",
        "  This is FINITE configured-model custody only; fullgate/newprojection acceptance PENDING.",
        "  FullR11/ENTRY/current18P/FeeSource/feeage/GuardFacts/CeilingSource/recheck/durability",
        "  INCOMPLETE; same-loop postgenesis independent signing-negative/positiveABA remain DEBT.",
        "  Private enum/library internals/function-code/hierarchy/process-memory rewriting excluded.",
        "  Routerdrift5 existing; no routerdeploy/LIVE. Continue SAME checkout/claim/sharedmemory.",
        "",
        "",
    ]
    return "\n".join(lines).encode("utf-8"), wc, lc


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
    assert evidence["schema"] == "same-r11-next-risk-projection-finite-checkpoint-input-v1"
    freeze = referenced(ACTUAL_FREEZE)
    assert freeze["head"] == EXPECTED_HEAD and freeze["count"] == 945
    assert {name: freeze["files"][name]["sha256"] for name in OWNED} == EXPECTED_FIVE
    assert evidence["adoption"]["sha256"] == freeze["adoption_sha256"]
    adoption = referenced(evidence["adoption"])
    assert adoption["knownSourcePropertyRedSha256"] == evidence["knownPropertyRed"]["sha256"]
    assert (
        evidence["knownPropertyRed"]["sha256"]
        == "e534fd120a6cebea14ebca2d0a1aa943b01859d24ddb59d586c6afc24be84422"
    )
    red = referenced(evidence["knownPropertyRed"])
    assert red["gate"]["verdict"] == "RED" and red["featureAccepted"] is False
    failed = referenced(evidence["knownFocusedRed"])
    assert (
        evidence["knownFocusedRed"]["sha256"]
        == "b15f78b5373545e96c54a2d0e92460de336bd94037f6dd5294a0bd1dc49d5684"
    )
    assert failed["actualOutcome"] == {"passed": 540, "failed": 1}
    stopped = referenced(evidence["knownWindowsStopped"])
    assert (
        evidence["knownWindowsStopped"]["sha256"]
        == "01e2d3d6a871834a6665de593c91666eaa442503897fd09848e4f9003a874d88"
    )
    assert stopped["result"]["exit"] == 4294967295 and stopped["featureAccepted"] is False
    application = referenced(evidence["application"])
    assert (
        evidence["application"]["sha256"]
        == "6998c2596d43e0f7a15122ec1043c9e2bbcbbd686c1da5c0cd11158ee64cb07f"
    )
    assert application["freeze_sha256"] == ACTUAL_FREEZE["sha256"]
    assert application["adoption_sha256"] == freeze["adoption_sha256"]
    windows = validate_finite(evidence["windows"], freeze)
    linux = validate_finite(evidence["linux"], freeze)
    assert windows["leg"] == "windows" and linux["leg"] == "linux"
    assert evidence["observedCounts"] == {
        "windows": len(windows["collected"]),
        "linux": len(linux["collected"]),
    }
    assert set(evidence["diagnostics"]) == {"owner", "property"}
    diagnostics = {
        kind: validate_diagnostic(kind, evidence["diagnostics"][kind], freeze)
        for kind in ("owner", "property")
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
        f"ACTIVE SAME configured-risk projection5applied+repair2/Codex01a15a21: "
        f"fresh Windows{windows_count}PASS/Linux{linux_count}PASS+bothactualHTTP regressions "
        "REJECTED/donor0; oldLinux540/1/sourcepropertyREDe534/stoppedW noPASS retained; "
        "newfullgate R11-PAPER-RISK-PROJECTION+readerV2+selectedpublication NEXT; fullR11/ENTRY INCOMPLETE;"
    ).encode("utf-8")
    updated_line = line[:start] + replacement + line[end:]
    assert new_hf.count(line) == 1
    new_hf = new_hf.replace(line, updated_line, 1)
    updates = [new_hf]
    for raw in originals[1:]:
        position = raw.index(b"CURRENT ")
        prefix = f"CURRENT {stamp} SAME repaired riskprojection finitecheckpoint; freshfullgateNEXT.\n".encode(
            "utf-8"
        )
        updates.append(raw[:position] + prefix + note + raw[position:])
    receipt_path = HERE.parent / "next-risk-projection-finite-checkpoint.json"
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
        "next": "commit source5+HANDOFF; normalSYNC0; new945freeze; bookkeeping generator; authoritative R11-PAPER-RISK-PROJECTION fullgate; readerV2; selectedpublication",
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
