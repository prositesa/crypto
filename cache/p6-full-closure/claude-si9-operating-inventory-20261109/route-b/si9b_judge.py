"""Read-only, source-bound SI9 Route B judge. It never contacts a router or authorizes retirement."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

FORMAT = "root.si9b.driver-input.v1"
SOURCE = "tests/unit/deploy/test_si9_route_b_controls.py"
SOURCE_FILES = (SOURCE, "scripts/linux_si9_root_control.py", "scripts/linux_gate.py")
FUNCTIONS = (
    "_si9b_capture_ids",
    "_si9b_accepted_capture",
    "_si9b_acceptance_document",
    "_si9b_accepted_kits",
    "_si9b_cleanup_binding",
    "_si9b_acceptance",
    "_si9b_o6_foreign",
    "_si9b_accepted_transition",
    "_si9b_retire_acceptance",
    "_si9b_q3_findings",
    "_si9b_tables",
    "_si9b_classify",
    "_si9b_owned",
    "_si9b_mount_path",
    "_si9b_components",
    "_si9b_mount_verdicts",
    "_si9b_windows",
    "_si9b_tokens",
    "_si9b_sha_rows",
    "_si9b_ordered",
    "_si9b_census_paths",
    "_si9b_image",
    "_si9b_u2_log_windows",
    "_si9b_probe_result_findings",
    "_si9b_transfer_findings",
    "_si9b_marker_findings",
    "_si9b_table_findings",
    "_si9b_fresh_findings",
    "_si9b_transition_findings",
    "_si9b_record_findings",
    "_si9b_u6_stderr_findings",
    "_si9b_act_findings",
    "_si9b_shell_findings",
    "_si9b_kat_text",
    "_si9b_namespace",
    "_si9b_init_findings",
    "_si9b_texts",
    "_si9b_bound",
    "_si9b_judge",
    "_si9b_retire_judge",
)

CONSTANTS = (
    "_O0",
    "_O1",
    "_O3",
    "_O4",
    "_O5",
    "_O6",
    "ROUTE_B_STEPS",
    "ROUTE_B_RETIRE",
    "_SI9B_TRANSITIONS",
    "_SI9B_Q3_SLOTS",
    "_SI9B_OUTCOMES",
    "_TOOL",
    "_SI9B_MOUNT_LISTS",
    "_SI9B_VERDICTS",
    "_SI9B_ROLE",
    "_SI9B_ACTS",
    "_SI9B_PUBLIC_TEXTS",
    "_SI9B_PRE_RETIRE_ACTS",
    "_SI9B_FILES",
    "_SI9B_SHELL_ACTS",
    "_SI9B_UID0",
    "_SI9B_HEX64",
    "_SI9B_RECORD_FORMAT",
    "_SI9B_CENSUS_FORMAT",
)


def git(work: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(work), *args], capture_output=True, encoding="utf-8", check=True
    )
    return result.stdout.strip()


def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for name, item in items:
        if name in value:
            raise ValueError("duplicate JSON member")
        value[name] = item
    return value


def document(raw: bytes) -> dict[str, Any]:
    value = json.loads(raw, object_pairs_hook=pairs)
    if type(value) is not dict:
        raise ValueError("JSON object required")
    return value


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def read(path: Path, limit: int) -> bytes:
    # One descriptor, exact same native identity before/after; no silently empty/unreadable input.
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > limit:
            raise ValueError("input is not a bounded regular file")
        raw = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
    fields = ("st_dev", "st_ino", "st_mode", "st_size", "st_mtime_ns", "st_ctime_ns")
    if len(raw) > limit or any(getattr(before, field) != getattr(after, field) for field in fields):
        raise ValueError("input changed during read")
    return raw


def identity(work: Path) -> dict[str, Any]:
    if git(work, "status", "--porcelain=v1", "--untracked-files=all"):
        raise ValueError("frozen source is dirty")
    branch = subprocess.run(
        ["git", "-C", str(work), "symbolic-ref", "-q", "HEAD"], capture_output=True
    )
    if branch.returncode != 1:
        raise ValueError("frozen detached source required")
    for name in SOURCE_FILES:
        blob = subprocess.run(
            ["git", "-C", str(work), "show", "HEAD:" + name], capture_output=True, check=True
        ).stdout
        if read(work / name, 2_097_152) != blob:
            raise ValueError("frozen physical source differs from native Git blob bytes")
    return {
        "head": git(work, "rev-parse", "HEAD"),
        "tree": git(work, "rev-parse", "HEAD^{tree}"),
        "files": {
            name: hashlib.sha256(read(work / name, 2_097_152)).hexdigest() for name in SOURCE_FILES
        },
    }


def original_judges(work: Path) -> dict[str, Any]:
    tree = ast.parse(read(work / SOURCE, 2_097_152).decode("utf-8"))
    nodes: list[ast.stmt] = []
    found: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in FUNCTIONS:
            if node.decorator_list:
                raise ValueError("judge function acquired decorators")
            nodes.append(node)
            found.add(node.name)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = {target.id for target in targets if isinstance(target, ast.Name)}
            if names & set(CONSTANTS):
                nodes.append(node)
    if found != set(FUNCTIONS):
        raise ValueError("fixed original judge functions missing")
    # Only original, reviewed public pins DATA code is imported, after exact source identity.
    sys.path[:0] = [str(work), str(work / "src")]
    from deploy.router import adv12_pins

    home = {
        "__name__": "original_si9b_readonly_judges",
        "ROOT": work,
        "json": json,
        "hashlib": hashlib,
        "re": re,
        "stat": stat,
        "Any": Any,
        "Final": Final,
        "adv12_pins": adv12_pins,
    }
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(work / SOURCE), "exec"), home)
    return home


def original_report_checker(work: Path) -> Any:
    """Use the actual frozen host-native grammar before exposing its receipt to the judge."""
    path = work / "scripts/linux_gate.py"
    tree = ast.parse(read(path, 2_097_152).decode("utf-8"))
    nodes = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "root_control_findings"
    ]
    if len(nodes) != 1 or nodes[0].decorator_list:
        raise ValueError("original closed native-report checker required")
    home = {
        "ROOT": work,
        "Mapping": Mapping,
        "Any": Any,
        "json": json,
        "hashlib": hashlib,
        "re": re,
    }
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), home)
    return home["root_control_findings"]


def evaluate(work: Path, manifest_path: Path, stage: str, previous: Path | None) -> dict[str, Any]:
    before = identity(work)
    manifest_raw = read(manifest_path, 2_097_152)
    manifest = document(manifest_raw)
    required = {
        "format",
        "source",
        "reports",
        "transcripts",
        "record",
        "census",
        "kit",
        "tar",
        "acceptance",
        "retire_acceptance",
    }
    if set(manifest) != required or manifest["format"] != FORMAT or manifest["source"] != before:
        raise ValueError("closed manifest/source identity required")
    raw_inputs: dict[str, bytes] = {"manifest": manifest_raw}
    evidence: dict[str, Any] = {"reports": {}, "transcripts": {}}
    check_report = original_report_checker(work)
    for group in ("reports", "transcripts"):
        if type(manifest[group]) is not dict:
            raise ValueError("closed input map required")
        for name, path in manifest[group].items():
            raw = read(Path(path), 2_097_152)
            raw_inputs[group + "/" + name] = raw
            if group == "reports":
                result = document(raw)
                if check_report(result):
                    raise ValueError("native report failed original frozen Source grammar")
                receipt = result["root_control"]["receipt"]
                expected_case = (
                    "si9b-prepare"
                    if name == "O0"
                    else "si9b-retire"
                    if name == "RETIRE"
                    else "si9b-observe"
                )
                if receipt["case"] != expected_case:
                    raise ValueError("native report is in the wrong original observation slot")
                evidence[group][name] = receipt
            else:
                evidence[group][name] = raw
    for name in ("record", "census", "kit"):
        raw = read(Path(manifest[name]), 2_097_152)
        raw_inputs[name] = raw
        evidence[name] = raw
    acceptance_raw = read(Path(manifest["acceptance"]), 65_536)
    raw_inputs["acceptance"] = acceptance_raw
    evidence["acceptance_json"] = acceptance_raw.decode("ascii")
    evidence["source_files"] = before["files"]
    if stage == "retire":
        if type(manifest["retire_acceptance"]) is not str:
            raise ValueError("Root accepted O6 file required")
        retirement_raw = read(Path(manifest["retire_acceptance"]), 65_536)
        raw_inputs["retire_acceptance"] = retirement_raw
        evidence["retire_acceptance_json"] = retirement_raw.decode("ascii")
    elif manifest["retire_acceptance"] is not None:
        raise ValueError("no retirement acceptance in pre-retire stage")
    export = document(evidence["record"])["steps"]["7_export"]
    tar = Path(manifest["tar"])
    digest = hashlib.sha256()
    with tar.open("rb") as stream:
        meta = os.fstat(stream.fileno())
        if not stat.S_ISREG(meta.st_mode) or meta.st_size != export["bytes"]:
            raise ValueError("actual image tar size differs")
        for block in iter(lambda: stream.read(1_048_576), b""):
            digest.update(block)
        after_tar = os.fstat(stream.fileno())
    tar_fields = ("st_dev", "st_ino", "st_mode", "st_size", "st_mtime_ns", "st_ctime_ns")
    if (
        any(getattr(meta, key) != getattr(after_tar, key) for key in tar_fields)
        or digest.hexdigest() != export["sha256"]
    ):
        raise ValueError("actual image tar changed/differs")
    judges = original_judges(work)
    if stage == "pre-retire":
        verdict = judges["_si9b_judge"](evidence)
    else:
        if previous is None:
            raise ValueError("retirement check requires retained pre-retire output")
        old_raw = read(previous, 2_097_152)
        raw_inputs["pre_retire"] = old_raw
        old = document(old_raw)
        if (
            old["source"] != before
            or old["stage"] != "pre-retire"
            or old["result"]["verdict"] != "GREEN"
            or old["tar"] != {"sha256": digest.hexdigest(), "bytes": meta.st_size}
            or document(retirement_raw)["pre_retire_json"].encode("ascii") != old_raw
        ):
            raise ValueError("original green pre-retire result/source required")
        for name, expected in old["inputs"].items():
            if name != "manifest" and (
                name not in raw_inputs or hashlib.sha256(raw_inputs[name]).hexdigest() != expected
            ):
                raise ValueError("original pre-retire input changed")
        # Re-run actual original pre-retire on the retained full inputs and require exact equality.
        if judges["_si9b_judge"](evidence) != old["result"]:
            raise ValueError("pre-retire inputs/result changed")
        verdict = judges["_si9b_retire_judge"](evidence)
    if identity(work) != before:
        raise ValueError("source changed during judgment")
    for name, raw in raw_inputs.items():
        if name == "manifest":
            path = manifest_path
        elif name == "pre_retire":
            path = previous
        elif "/" in name:
            group, key = name.split("/", 1)
            path = Path(manifest[group][key])
        else:
            path = Path(manifest[name])
        if path is None or read(path, 2_097_152) != raw:
            raise ValueError("archived evidence changed during judgment")
    return {
        "format": "root.si9b.driver-result.v1",
        "source": before,
        "stage": stage,
        "result": verdict,
        "inputs": {name: hashlib.sha256(raw).hexdigest() for name, raw in raw_inputs.items()},
        "tar": {"sha256": digest.hexdigest(), "bytes": meta.st_size},
        "ready_claimed": False,
        "native_acceptance": "ROOT_DISPOSITION_REQUIRED",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worktree", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--stage", choices=("pre-retire", "retire"), required=True)
    parser.add_argument("--pre-retire", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = evaluate(args.worktree, args.manifest, args.stage, args.pre_retire)
    with args.out.open("xb") as output:
        output.write(canonical(result) + b"\n")
    print(result["result"]["verdict"], args.out)
    return 0 if result["result"]["verdict"] == "GREEN" else 1


if __name__ == "__main__":
    raise SystemExit(main())
