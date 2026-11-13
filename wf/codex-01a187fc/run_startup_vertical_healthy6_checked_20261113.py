"""Root-only checked source seal, original pre-gate, and HEALTHY6 diagnostic.

Requires an explicit final commit/tree, Core packet SHA, fresh evidence/worktrees,
and --execute. This tool changes no source, branch, index, HANDOFF, or native host.
It uses the existing canonical adapters unchanged and never qualifies a phase.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

R = Path("C:/Users/NSDAA/CRYPTO")
B_REL = ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
B = R / B_REL
PROTECTED = "deploy/router/bootstrap.toml"
RETAINED_HEAD = "841f15dee50416bf280f0113a35f98d7685fb8e8"
CORE = {
    "src/trader/agent/brain/runtime.py",
    "src/trader/sys/service/brain_account_context.py",
    "src/trader/sys/service/brain_account_operation.py",
    "src/trader/sys/service/brain_current_status.py",
    "src/trader/sys/service/brain_status_current.py",
    "src/trader/sys/service/brain_status_query.py",
    "src/trader_harness/supervisor/account_control.py",
    "src/trader_harness/supervisor/control_worker.py",
    "tests/unit/brain/test_current_status_control_worker.py",
    "tests/unit/service/test_brain_current_status.py",
}
SAFEBOX = {
    "src/trader_safebox/attestd/accounts.py",
    "src/trader_safebox/attestd/helper_client.py",
    "src/trader_safebox/attestd/protocol.py",
    "src/trader_safebox/attestd/server.py",
    "src/trader_safebox/attestd/status_core_rpc.py",
    "src/trader_safebox/attestd/status_current_wire.py",
    "src/trader_safebox/attestd/status_execution.py",
    "src/trader_safebox/attestd/status_identity_match.py",
    "src/trader_safebox/attestd/status_identity_rpc.py",
    "src/trader_safebox/attestd/status_protocol.py",
    "tests/safebox/attestd/test_current_status_context.py",
    "tests/safebox/attestd/test_current_status_native_execution.py",
}
RETAINED = {
    "src/trader/sys/service/brain.py",
    "src/trader/sys/service/server.py",
    "deploy/router/brain_account_homes.py",
    "tests/unit/deploy/test_brain_current_status_root.py",
    "src/trader/sys/service/brain_canary_schedule.py",
    "tests/safebox/attestd/test_current_account_status_protocol.py",
    "src/trader_safebox/data/MANIFEST.toml",
}
DEPENDENCY_FOUR = {
    "deploy/router/brain_root_policy.py",
    "tests/unit/deploy/test_brain_clock_daemon_relay.py",
    "tests/unit/deploy/test_brain_status_cancel_native.py",
    "tests/unit/deploy/test_image_context.py",
}
NEW_TESTS = sorted(name for name in CORE | SAFEBOX | RETAINED if name.startswith("tests/")
                   and name != "tests/safebox/attestd/test_current_account_status_protocol.py")
NATIVE_HEALTHY = (
    "tests/unit/brain/test_current_status_control_worker.py::"
    "test_original_native_unix_v2_client_returns_positive_after_sealed_output_eof_and_cleanup"
)
PG_ADAPTER = "_wf/codex-01a187fc/run_p6_actual_source_counts_2511_2513_20261113.py"
BOUNDED = "_wf/codex-01a187fc/run_image_failed2_bounded_20261113.py"
ARCHIVE = "_wf/codex-01a187fc/archive_current_bounded_x86.py"
TOOL_PINS = {
    PG_ADAPTER: "04a8bb25014b4488f758c2d4a576842db2b449f26f5ba561ff3d08a19d72ae3e",
    BOUNDED: "4ce1e3f0cf929456486fb5bff15c664ef193184faede25755cdb9308655b63c2",
    ARCHIVE: "da27eddebb3d608ec231938683bfdec6d5cb5fc914c00f7bc3376583aafc407c",
    "_wf/claude-85437152/pregate.py": "3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7",
    "_wf/claude-85437152/run_with_receipt.py": "845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db",
    "_wf/codex-01a187fc/run_nohc_source_pregate_20261112.py": "14b8d67fc1b57d744266f258c794220c1ab0f0ab66c54a0be27f80c38eea0267",
}
SB_PACKET_REL = B_REL + "/safebox-author-v1/rpc2-denied-implementation-v1/final-source-v1/FROZEN.json"
SB_PACKET_SHA = "06a45f75d5552b0239f859b60e7e7d5fa996496b6dfdcc8f757adb62c1607123"
STATIC_INPUT_PINS = {
    SB_PACKET_REL: SB_PACKET_SHA,
    B_REL + "/CLAIM.json": "8d9381870da0ba416037cb3c4ab0ebcce3f7e78a5f90b8c19597398754bed263",
    B_REL + "/rpc2-denied-amendment-v1/CLAIM.json": "db4a7aa1ba70b8e4153dd716c8fbfabaccd163434de6d3510765e5925d5a6817",
    B_REL + "/healthy-first-controls-v1/SELECTORS.json": "28ba2a98d1c06695cf100c37db821a91a769bf9b92f45152afed856e6cc42a2d",
}
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def extended(path: Path) -> Path:
    assert path.is_absolute() and path.is_relative_to(R) and ".." not in path.parts
    return Path("\\\\?\\" + str(path)) if sys.platform == "win32" else path


def relative_path(value: str, root: Path) -> Path:
    rel = Path(value)
    assert not rel.is_absolute() and ".." not in rel.parts
    path = R / rel
    assert path.is_relative_to(root) and path != root
    # No path/stat/read/hash ever reaches the protected source NAME.
    assert path != R / PROTECTED
    for item in [path, *path.parents]:
        assert not extended(item).is_symlink()
        if item == R:
            break
    return path


def write_json(path: Path, value: object) -> None:
    with extended(path).open("xb") as output:
        output.write((json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


class StopRun(Exception):
    def __init__(self, stage: str, code: int):
        super().__init__(stage)
        self.stage, self.code = stage, code if code > 0 else 1


def tree_rows(raw: bytes) -> dict[str, dict[str, str]]:
    rows = {}
    for value in raw.split(b"\0"):
        if not value:
            continue
        metadata, name = value.split(b"\t", 1)
        mode, kind, oid = metadata.decode("ascii").split()
        assert kind == "blob" and mode in {"100644", "100755"}
        name_text = name.decode("utf-8")
        assert name_text not in rows
        rows[name_text] = {"mode": mode, "kind": kind, "oid": oid}
    return rows


def literal_names(value: ast.expr) -> list[str]:
    names = ast.literal_eval(value)
    names = [name.strip() for name in names.split(",")] if isinstance(names, str) else names
    assert isinstance(names, (list, tuple)) and names
    assert all(isinstance(name, str) and name.isidentifier() and name != "request" for name in names)
    assert len(set(names)) == len(names)
    return list(names)


def census(name: str, raw: bytes) -> list[dict[str, object]]:
    source = raw.decode("utf-8")
    tree = ast.parse(source, filename=name)
    # Inspect all literal parametrize calls, including helper/nested definitions.
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize":
            assert len(node.args) >= 2
            literal_names(node.args[0])
    result = []

    def visit(body: list[ast.stmt], prefix: list[str]) -> None:
        for node in body:
            if isinstance(node, ast.ClassDef):
                visit(node.body, [*prefix, node.name])
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                cases, parameters = 1, []
                for decorator in node.decorator_list:
                    if (isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute)
                            and decorator.func.attr == "parametrize"):
                        names = literal_names(decorator.args[0])
                        values = decorator.args[1]
                        assert isinstance(values, (ast.List, ast.Tuple)) and values.elts
                        cases *= len(values.elts)
                        parameters.append({"names": names, "literal_rows": len(values.elts)})
                selector = "::".join([name, *prefix, node.name])
                result.append({"selector": selector, "literal_cases": cases, "parameters": parameters,
                               "function_line": node.lineno,
                               "function_AST_sha256": sha(ast.dump(node, include_attributes=False).encode("utf-8")),
                               "source_sha256": sha(raw)})

    visit(tree.body, [])
    assert result and len({row["selector"] for row in result}) == len(result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("head")
    parser.add_argument("tree")
    parser.add_argument("count", type=int)
    parser.add_argument("evidence_relative")
    parser.add_argument("pregate_work")
    parser.add_argument("healthy_work")
    parser.add_argument("label")
    parser.add_argument("core_packet_relative")
    parser.add_argument("core_packet_sha256")
    parser.add_argument("--dependency-proof-relative", required=True)
    parser.add_argument("--dependency-proof-sha256", required=True)
    parser.add_argument("--execute", action="store_true", required=True)
    args = parser.parse_args()
    assert re.fullmatch("[0-9a-f]{40}", args.head) and re.fullmatch("[0-9a-f]{40}", args.tree)
    assert args.count == 2513 and re.fullmatch("[0-9a-f]{64}", args.core_packet_sha256)
    assert args.dependency_proof_sha256 == "540f78beae6960545aa67c48de66781e1db0266f14941a57ed729c42707695da"
    assert re.fullmatch("DIAG-P6-STARTUP-HEALTHY6-[A-Z0-9-]+", args.label)
    assert args.label.endswith("-A")
    assert args.pregate_work != args.healthy_work
    for value in (args.pregate_work, args.healthy_work):
        assert re.fullmatch("[a-z0-9-]+", value)
    evidence = relative_path(args.evidence_relative, B)
    assert not extended(evidence).exists() and extended(evidence.parent).is_dir()
    extended(evidence).mkdir()
    script = Path(__file__).resolve()
    script_sha = sha(script.read_bytes())
    stage_results = []
    overall = {"utc_start": utc(), "workflow_pid": os.getpid(), "head": args.head, "tree": args.tree,
               "git_metadata_count": args.count, "script": str(script), "script_sha256": script_sha,
               "scope": "DIAGNOSTIC_NOT_QUALIFYING", "label": args.label,
               "source_changes": False, "runtime_credit": False, "stages": stage_results}
    write_json(evidence / "START.json", overall)

    def stage(name: str, command: list[str], *, data: bytes | None = None,
              allow_failure: bool = False) -> tuple[int, bytes]:
        assert re.fullmatch("[a-z0-9-]+", name)
        start = {"utc": utc(), "workflow_pid": os.getpid(), "command": command,
                 "stdin_sha256": sha(data) if data is not None else None}
        with extended(evidence / (name + ".stdout.log")).open("xb") as out:
            with extended(evidence / (name + ".stderr.log")).open("xb") as err:
                child = subprocess.Popen(command, cwd=R, env=ENV, stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
                                         stdout=out, stderr=err)
                start["child_pid"] = child.pid
                write_json(evidence / (name + ".PROCESS.json"), start)
                print("STARTUP_ORCHESTRATION_STAGE_RUNNING", name, child.pid, flush=True)
                child.communicate(input=data)
                code = child.returncode
        stdout = extended(evidence / (name + ".stdout.log")).read_bytes()
        stderr = extended(evidence / (name + ".stderr.log")).read_bytes()
        result = {"name": name, "utc": utc(), "exit": code, "stdout_sha256": sha(stdout),
                  "stderr_sha256": sha(stderr), "child_pid": child.pid}
        write_json(evidence / (name + ".RESULT.json"), result)
        stage_results.append(result)
        print("STARTUP_ORCHESTRATION_STAGE_TERMINAL", name, code, flush=True)
        if code and not allow_failure:
            raise StopRun(name, code)
        return code, stdout

    def checks() -> None:
        assert sha(script.read_bytes()) == script_sha
        for name, expected in TOOL_PINS.items():
            assert sha((R / name).read_bytes()) == expected, name
        for name, expected in input_pins.items():
            assert sha(extended(relative_path(name, B)).read_bytes()) == expected, name

    try:
        for value in (args.pregate_work, args.healthy_work):
            assert not (R / ".claude/worktrees" / value).exists()
        receipt_path = R / ".cache/integration/receipts" / (args.label + ".json")
        assert not extended(receipt_path).exists()
        core_path = relative_path(args.core_packet_relative, B / "core-runner-author-v1")
        assert core_path.name in {"CHECKPOINT.json", "FROZEN.json"}
        input_pins = dict(STATIC_INPUT_PINS)
        input_pins[args.core_packet_relative] = args.core_packet_sha256
        dependency_path = relative_path(args.dependency_proof_relative, B / "root-homes-pin-repair-v1")
        assert dependency_path.name == "REPAIR_PROOF.json"
        input_pins[args.dependency_proof_relative] = args.dependency_proof_sha256
        checks()
        core_raw = extended(core_path).read_bytes()
        sb_raw = extended(R / SB_PACKET_REL).read_bytes()
        core_packet, sb_packet = json.loads(core_raw), json.loads(sb_raw)
        assert set(core_packet["sources"]) == CORE
        assert set(sb_packet["sources"]) == SAFEBOX
        source_pins = {}
        source_sizes = {}
        for name, row in core_packet["sources"].items():
            assert isinstance(row, dict) and re.fullmatch("[0-9a-f]{64}", row["sha256"])
            assert type(row["bytes"]) is int and row["bytes"] > 0
            source_pins[name], source_sizes[name] = row["sha256"], row["bytes"]
        for name, value in sb_packet["sources"].items():
            assert isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)
            source_pins[name] = value
        dependency_raw = extended(dependency_path).read_bytes()
        dependency = json.loads(dependency_raw)
        assert set(dependency["after_pins"]) == DEPENDENCY_FOUR
        assert dependency["total_literal_changes"] == 6 and dependency["source_before_after_static_held"] is True
        assert dependency["RootPolicy_identity_only_exception"] == {
            "baseline": "23f70ffaa64ccb26c9d3450585b559b1e5bcade11d8808d13d71beabc41e794e",
            "candidate": "cd7028366153fe6cdd46ed20c22fc09ba5f5d384797538e3c2396eb9538be6cf",
            "only_changed_policy_value": "_PRODUCTION_HOME_SHA",
        }
        assert dependency["MF_rows_kinds_bindings_unchanged"] is True
        assert all(row["exit"] == 0 for row in dependency["static"].values())
        assert all(row["whole_byte_inverse_exact"] and row["all_AST_except_claimed_literal_values_exact"]
                   and row["all_assertions_AST_exact"] and row["all_native_policy_functions_AST_exact"]
                   for row in dependency["sources"].values())
        source_pins.update(dependency["after_pins"])
        with extended(evidence / "DEPENDENCY_FOUR_PROOF.json").open("xb") as output:
            output.write(dependency_raw)
        overall["original_named_scope"] = 29
        overall["separate_dependency_scope"] = 4
        overall["composed_named_scope"] = 33
        overall["dependency_proof_sha256"] = args.dependency_proof_sha256
        with extended(evidence / "CORE_PACKET.json").open("xb") as output:
            output.write(core_raw)
        with extended(evidence / "SAFEBOX_PACKET.json").open("xb") as output:
            output.write(sb_raw)
        git = ["git", "-c", "core.fsmonitor=false", "-C", str(R)]
        _, tree_raw = stage("git-tree", [*git, "rev-parse", args.head + "^{tree}"])
        assert tree_raw.decode("ascii").strip() == args.tree
        _, inventory_raw = stage("git-inventory", [*git, "ls-tree", "-r", "-z", args.head])
        inventory = tree_rows(inventory_raw)
        assert len(inventory) == args.count and PROTECTED not in inventory
        _, retained_raw = stage("git-retained-inventory", [*git, "ls-tree", "-r", "-z", RETAINED_HEAD])
        retained_inventory = tree_rows(retained_raw)
        assert all(inventory[name] == retained_inventory[name] for name in RETAINED)
        scope = sorted(CORE | SAFEBOX | RETAINED | DEPENDENCY_FOUR)
        assert len(scope) == 33 and PROTECTED not in scope and len(NEW_TESTS) == 5
        oids = sorted({inventory[name]["oid"] for name in scope})
        _, bodies = stage("git-public-source-blobs", [*git, "cat-file", "--batch"],
                          data=("\n".join(oids) + "\n").encode("ascii"))
        blobs, offset = {}, 0
        for oid in oids:
            end = bodies.index(b"\n", offset)
            header_oid, kind, size_text = bodies[offset:end].decode("ascii").split()
            size = int(size_text)
            assert header_oid == oid and kind == "blob" and size >= 0
            raw = bodies[end + 1:end + 1 + size]
            assert bodies[end + 1 + size:end + 2 + size] == b"\n"
            assert hashlib.sha1(b"blob " + str(size).encode("ascii") + b"\0" + raw).hexdigest() == oid
            blobs[oid] = raw
            offset = end + 2 + size
        assert offset == len(bodies)
        sources = {name: blobs[inventory[name]["oid"]] for name in scope}
        for name, expected in source_pins.items():
            assert sha(sources[name]) == expected, name
            if name in source_sizes:
                assert len(sources[name]) == source_sizes[name], name
        assert sha(sources["src/trader_safebox/data/MANIFEST.toml"]) == "e43c5fe38b26f5c7341c583e20375b97a7ca744e8f3fc1994714db889ac91798"
        write_json(evidence / "SOURCE_PINS.json", {name: {**inventory[name], "sha256": sha(raw), "bytes": len(raw)}
                                                  for name, raw in sources.items()})
        test_rows = [row for name in NEW_TESTS for row in census(name, sources[name])]
        old_selectors = json.loads(extended(R / (B_REL + "/healthy-first-controls-v1/SELECTORS.json")).read_bytes())
        assert isinstance(old_selectors, list) and len(old_selectors) == 4 and len(set(old_selectors)) == 4
        selectors = [*old_selectors, NATIVE_HEALTHY]
        assert len(set(selectors)) == 5
        by_selector = {row["selector"]: row for row in test_rows}
        assert len(by_selector) == len(test_rows) and all(selector in by_selector for selector in selectors)
        selected = [by_selector[selector] for selector in selectors]
        assert sum(row["literal_cases"] for row in selected) == 6
        healthy = evidence / "healthy6"
        extended(healthy).mkdir()
        write_json(healthy / "SELECTORS.json", selectors)
        write_json(healthy / "ALL_NEW_SELECTORS.json", test_rows)
        write_json(healthy / "PREFLIGHT.json", {"head": args.head, "tree": args.tree, "selected": selected,
                   "selector_count": 5, "literal_case_count": 6, "allnew5_functions": len(test_rows),
                   "allnew5_literal_cases": sum(row["literal_cases"] for row in test_rows),
                   "source_pins": {name: sha(sources[name]) for name in NEW_TESTS},
                   "selectors_sha256": sha(extended(healthy / "SELECTORS.json").read_bytes()),
                   "no_reserved_literal_request": True, "status": "FROZEN_AST_ONLY_ALL_RUNTIME_UNRUN",
                   "limits": "Native Unix mechanisms use labelled role/endpoint/corpus DATA; no native authorization, real sign-in, default, release or phase acceptance."})
        for name in ("SELECTORS.json", "ALL_NEW_SELECTORS.json", "PREFLIGHT.json"):
            path = healthy / name
            input_pins[path.relative_to(R).as_posix()] = sha(extended(path).read_bytes())
        checks()
        pg = evidence / "pregate"
        stage("pregate", [sys.executable, "-I", "-B", "-X", "utf8", str(R / PG_ADAPTER),
                          args.head, args.tree, str(args.count), pg.relative_to(R).as_posix(), args.pregate_work])
        pg_result = json.loads(extended(pg / "RESULT.json").read_bytes())
        assert pg_result["head"] == args.head and pg_result["tree"] == args.tree
        assert pg_result["exit"] == 0 and pg_result["included_RAW_and_all_metadata_before_after_exact"] is True
        assert pg_result["git_metadata_count"] == pg_result["physical_included_count"] == args.count
        assert pg_result["protected_physical"] is None and pg_result["actual_affected_paths"]
        assert sha(extended(pg / "AFTER.json").read_bytes()) == pg_result["after_sha256"]
        assert extended(pg / "BEFORE.json").read_bytes() == extended(pg / "AFTER.json").read_bytes()
        checks()
        code, _ = stage("healthy6", [sys.executable, "-I", "-B", "-X", "utf8", str(R / BOUNDED),
                         pg.relative_to(R).as_posix(), args.healthy_work, args.label, "pytest", "A",
                         (healthy / "SELECTORS.json").relative_to(R).as_posix()], allow_failure=True)
        run_dir = healthy / args.label
        outer = json.loads(extended(run_dir / "OUTER_RESULT.json").read_bytes())
        assert outer["head"] == args.head and outer["exit"] == code
        assert outer["included_RAW_and_all_metadata_before_after_exact"] is True
        # The canonical archive validates the actual receipt and strict report;
        # it is invoked for terminal pytest failures as well as successful runs.
        # A wrapper refusal with no strict report remains a refusal, never a result.
        actual_summary = R / ".claude/worktrees" / args.healthy_work / ".cache/linux-gate" / args.label / "run-0001/summary.json"
        if not extended(receipt_path).is_file() or not extended(actual_summary).is_file():
            raise StopRun("healthy6-refusal-or-missing-strict-report", code or 2)
        stage("archive-healthy6", [sys.executable, "-I", "-B", "-X", "utf8", str(R / ARCHIVE),
                                   run_dir.relative_to(R).as_posix()])
        actual_raw = extended(run_dir / "ROOT_ACTUAL_RESULT.json").read_bytes()
        actual = json.loads(actual_raw)
        overall["actual_result_relative"] = (run_dir / "ROOT_ACTUAL_RESULT.json").relative_to(R).as_posix()
        overall["actual_result_sha256"] = sha(actual_raw)
        overall["actual_outcomes"] = actual["outcomes"]
        assert actual["head"] == args.head and actual["tree"] == args.tree and actual["exit"] == code
        assert actual["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
        assert actual["scope"] == "DIAGNOSTIC_NOT_QUALIFYING"
        checks()
        if code:
            raise StopRun("healthy6-pytest-failed-actuals-archived", code)
        assert actual["verdict"] == "GREEN" and actual["outcomes"] == {"passed": 6}
        assert actual["failures"] == [] and actual["skips"] == {}
        overall["exit"] = 0
        overall["status"] = "TERMINAL_HEALTHY6_DIAGNOSTIC_ONLY_NO_FORMAL_OR_PHASE_ACCEPTANCE"
    except BaseException as error:
        overall["exit"] = error.code if isinstance(error, StopRun) else 2
        overall["status"] = "HOLD_DEPENDENT_SEQUENCE_STOPPED_PRESERVE_ALL_PRIOR_RESULTS"
        overall["failure"] = {"type": type(error).__name__, "detail": str(error),
                              "stage": error.stage if isinstance(error, StopRun) else None}
    overall["utc_end"] = utc()
    overall["remaining"] = ["Author-owned failed-source repair if needed", "Root release before complete affected/formal scope",
                            "Integrated review", "Native/cohort/default/portal/VERSION/final train/verified merges/release/deployment/full Phase6"]
    write_json(evidence / "RESULT.json", overall)
    print("STARTUP_ORCHESTRATION_TERMINAL", overall["exit"], overall["status"], flush=True)
    print("RESULT_SHA256", sha(extended(evidence / "RESULT.json").read_bytes()), flush=True)
    return overall["exit"]


if __name__ == "__main__":
    raise SystemExit(main())
