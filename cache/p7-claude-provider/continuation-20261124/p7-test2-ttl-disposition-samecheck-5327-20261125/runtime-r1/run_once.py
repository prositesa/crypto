"""Exactly ONE official Linux x86 pytest-B workflow DIAG; preserve first result."""

from __future__ import annotations

# ruff: noqa: INP001, S603, S607, T201 -- Fixed original workflow/Docker metadata argv, no shell or target command.
import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
HEAD = "e9193b3aa05e3ac92cb2c5996b29f3cded987c67"
TREE = "c08ab20cdc1a8afe336ac069735cddf2f414b6b2"
CONFIG_SHA = "02bddcca7694300816f8cf8e2c46b48908ad34c3ecdc8db3a4a392c4ac0c9314"
LABEL = "DIAG-P7-SAMECHECK-CONSUMER9-E919-X86-20261125"
FILES = (
    "test_same_check_consumer.py",
    "native_disposition.py",
    "dispose_once.py",
    "native_readonly_probe.py",
    "namespace_mechanics.py",
    "actual-p7-public-facts.json",
    "NATIVE_PREFIX.py.txt",
    "original_namespace_source.txt",
)


def load(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("same_check_controls_original_qualify", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Original shared receipt workflow unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    q = load(C / "_wf/claude-85437152/qualify.py")
    manifest = json.loads((A / "CONTROL_MANIFEST.json").read_bytes())
    output = A / "linux"
    parent = C / ".cache/integration/frozen"
    frozen = parent / LABEL
    if output.exists() or q.receipt.present(frozen):
        raise RuntimeError("One fresh diagnostic name required; no replay")
    output.mkdir(exist_ok=False)
    q.receipt.git(C, "worktree", "add", "--detach", str(frozen), HEAD)
    before = q.receipt.ident(frozen)
    if (
        before["head"] != HEAD
        or before["tree"] != TREE
        or not before["detached"]
        or before["status_porcelain"]
    ):
        raise RuntimeError("Exact clean detached generic development source required")
    if hashlib.sha256((frozen / "pyproject.toml").read_bytes()).hexdigest() != CONFIG_SHA:
        raise RuntimeError("Original exact source configuration differs")
    fixture = frozen / ".cache/p7-samecheck-consumer"
    fixture.mkdir(parents=True, exist_ok=False)
    pins = {}
    for name in FILES:
        raw = (A / name).read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != manifest["files"][name]:
            raise RuntimeError("Byte-pinned control input changed; preserve refusal")
        (fixture / name).write_bytes(raw)
        pins[name] = digest
    args = [
        "pytest",
        "--leg",
        "B",
        "--label",
        LABEL,
        "--",
        "-c",
        "/work/pyproject.toml",
        "-s",
        "/src/.cache/p7-samecheck-consumer/test_same_check_consumer.py",
    ]
    q.receipt.write_json(
        output / "COMMAND.json",
        {
            "scope": "NINE_CONSUMER_WORKFLOW_DIAG_ONLY_NOT_TARGET_OR_QUALIFICATION",
            "label": LABEL,
            "head": HEAD,
            "tree": TREE,
            "frozen": str(frozen),
            "source_config_sha256": CONFIG_SHA,
            "source_before": before,
            "argv": [str(sys.executable), "-I", "scripts/linux_gate.py", *args],
            "pins": pins,
            "network": False,
            "original_leg": "B",
            "pytest_config": "/work/pyproject.toml",
            "cache_or_warnings_disabled": False,
            "Tool_SOURCE": "BOUND5327_NOT_USED_BY_UNIT_CASES",
            "incident737_or_source2_changes": False,
        },
    )
    code, receipt = q.receipt.run_receipted(frozen, LABEL, args, diagnostic=True, expected=before)
    q.receipt.write_json(
        output / "RESULT.json",
        {
            "label": LABEL,
            "exit": code,
            "head": HEAD,
            "receipt": receipt,
            "pins": pins,
            "workflow_DIAG_only": True,
            "native_or_phase": False,
        },
    )
    docker = subprocess.run(
        ["docker", "ps", "-aq", "--filter", "label=trader.linux-gate.label=" + LABEL],
        capture_output=True,
        check=False,
        timeout=30,
    )
    (output / "docker.stdout.txt").write_bytes(docker.stdout)
    (output / "docker.stderr.txt").write_bytes(docker.stderr)
    q.receipt.write_json(
        output / "OWNED_DOCKER.json",
        {
            "exit": docker.returncode,
            "owned_container_ids": docker.stdout.decode("ascii").split(),
            "filter": "label=trader.linux-gate.label=" + LABEL,
            "metadata_only_no_manual_cleanup": True,
        },
    )
    leaves = q.collected_logs(frozen / ".cache/linux-gate" / LABEL, "linux-gate")
    if not any(name.endswith("/summary.json") for name in leaves) or not any(
        name.endswith(".log") for name in leaves
    ):
        raise RuntimeError("Actual Gate summary/pytest leaves unavailable; preserve frozen")
    archive, digest = q.archive_logs(output, frozen, LABEL)
    with zipfile.ZipFile(archive) as saved:
        if any(name not in saved.namelist() for name in leaves):
            raise RuntimeError("Actual Gate leaves absent from byte-verified archive")
        members = saved.namelist()
    q.receipt.write_json(
        A / "ARCHIVE.json",
        {
            "archive": str(archive),
            "sha256": digest,
            "members": members,
            "actual_gate_leaves": sorted(leaves),
            "receipt": str(C / ".cache/integration/receipts" / (LABEL + ".json")),
        },
    )
    if docker.returncode != 0 or docker.stdout.strip():
        raise RuntimeError("Owned Docker0 not proven; archived raw state, preserve frozen")
    if not q.terminal_summary(frozen, argparse.Namespace(label=LABEL, target="x86"), receipt):
        raise RuntimeError("Original terminal/source gate refused cleanup; preserve frozen")
    q.cleanup(frozen, parent, C, before)
    q.receipt.write_json(
        A / "CLEANUP.json",
        {
            "owned_frozen_removed": not q.receipt.present(frozen),
            "owned_docker": [],
            "archive_sha256": digest,
            "old_incident737_and_source2_branches_untouched": True,
        },
    )
    print(json.dumps({"exit": code, "archive": str(archive), "sha256": digest}))
    return int(code)


if __name__ == "__main__":
    raise SystemExit(main())
