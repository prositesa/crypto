"""ROOT-only offline binding of the UID helper to one accepted immutable archive.

Does not import product modules, Docker, pytest or the gate. Numeric bounds are
explicit fixture settings chosen by ROOT; the watch limits are the accepted
native component-test literal, never proposed product quota defaults.
"""

from __future__ import annotations
import argparse
import ast
import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = HERE.parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def constants():
    tree = ast.parse((HERE / "run_uid_route.py").read_text(encoding="utf-8"))
    wanted = {
        "GATE_SHA",
        "SOURCE_READY",
        "CONTROL_IDS",
        "REQUIRED_SOURCE",
        "ROOT_COMMAND",
        "S09_READY",
        "CORPUS_FIXTURE",
    }
    found = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and target.id in wanted:
                found[target.id] = ast.literal_eval(node.value)
    if set(found) != wanted:
        raise ValueError("launcher literal binding set differs")
    return found


def component_limits(source):
    path = source / "tests/safebox/attestd/test_call_fault.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "WatchLimits"
    ]
    if len(calls) != 1 or calls[0].keywords:
        raise ValueError("accepted component fixture limits shape differs")
    values = [ast.literal_eval(node) for node in calls[0].args]
    if len(values) != 4 or any(
        type(value) is not int or value <= 0 for value in values
    ):
        raise ValueError("accepted component fixture limits are not positive literals")
    return dict(
        zip(
            (
                "max_stdout_bytes",
                "max_frame_bytes",
                "max_json_depth",
                "read_chunk_bytes",
            ),
            values,
            strict=True,
        )
    )


def prepare(archive, *, timeout_ms, tmpfs_bytes, child_log_cap_bytes):
    binding = constants()
    archive = archive.resolve(strict=True)
    if not archive.is_relative_to(CACHE / "linux-archives"):
        raise ValueError("archive must be in the canonical linux-archives")
    manifest = json.loads((archive / "manifest.json").read_text(encoding="utf-8"))
    source = (archive / "source").resolve(strict=True)
    if source.parent != archive or not re.fullmatch(r"[0-9a-f]{40}", manifest["head"]):
        raise ValueError("archive source/head shape differs")
    if sha(archive / "source.zip") != manifest["archive_sha256"]:
        raise ValueError("immutable ZIP pin differs")
    pins = manifest["files"]
    observed = {}
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source)
        if relative.parts[0] == ".cache":
            continue
        if path.is_symlink() or path.is_junction():
            raise ValueError("source symlink/junction is unsupported")
        if path.is_file():
            observed[relative.as_posix()] = sha(path)
    if observed != pins or pins.get("scripts/linux_gate.py") != binding["GATE_SHA"]:
        raise ValueError("full immutable source inventory/gate differs")
    authority = (
        CACHE / "p6-authenticated-fault-client/actual-source/proof/source-ready.json"
    )
    if sha(authority) != binding["SOURCE_READY"]:
        raise ValueError("accepted client source-ready authority differs")
    ready = json.loads(authority.read_text(encoding="utf-8"))
    if any(pins.get(row["path"]) != row["sha256"] for row in ready["files"]):
        raise ValueError(
            "archive does not contain the exact four accepted client files"
        )
    s09_authority = HERE.parent / "v2/proof/source-ready.json"
    if sha(s09_authority) != binding["S09_READY"]:
        raise ValueError("owned S09 source-ready authority differs")
    s09 = json.loads(s09_authority.read_text(encoding="utf-8"))
    if any(pins.get(row["path"]) != row["sha256"] for row in s09["files"]):
        raise ValueError("archive lacks the exact five tracked S09 files")
    corpus = json.loads(
        (source / binding["CORPUS_FIXTURE"]).read_text(encoding="utf-8")
    )
    stdout = "".join(line + "\n" for line in corpus["input"]["stdout_lines"]).encode(
        "utf-8"
    )
    if hashlib.sha256(stdout).hexdigest() != s09["stdout_sha256"]:
        raise ValueError("tracked S09 writer payload differs")
    for value in (timeout_ms, tmpfs_bytes, child_log_cap_bytes):
        if type(value) is not int or value <= 0:
            raise ValueError("explicit positive fixture settings required")
    if child_log_cap_bytes >= tmpfs_bytes:
        raise ValueError("captured child log bound does not fit the bounded tmpfs")
    # No guessed product timeout/clock/cap: ROOT supplies these fixture-only waits.
    return {
        "schema": "p6-tracked-s09-uid-route-plan-v1",
        "head": manifest["head"],
        "gate_sha256": binding["GATE_SHA"],
        "source_files": {name: pins[name] for name in binding["REQUIRED_SOURCE"]},
        "lock_pins": {
            name: pins[name] for name in ("requirements.lock", "requirements-dev.lock")
        },
        "fixture_sha256": sha(HERE / "uid_fixture.py"),
        "source_ready_sha256": binding["SOURCE_READY"],
        "expected_control_ids": binding["CONTROL_IDS"],
        "command_shape": list(binding["ROOT_COMMAND"]),
        "fixture_timeout_ms": timeout_ms,
        "tmpfs_bytes": tmpfs_bytes,
        "child_log_cap_bytes": child_log_cap_bytes,
        "watch_limits": component_limits(source),
        "s09_source_ready_sha256": binding["S09_READY"],
        "corpus_fixture_path": binding["CORPUS_FIXTURE"],
        "corpus_fixture_sha256": s09["fixture_sha256"],
        "corpus_stdout_sha256": s09["stdout_sha256"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--plan-file", required=True, type=Path)
    parser.add_argument("--fixture-timeout-ms", required=True, type=int)
    parser.add_argument("--tmpfs-bytes", required=True, type=int)
    parser.add_argument("--child-log-cap-bytes", required=True, type=int)
    args = parser.parse_args()
    plan = prepare(
        args.archive,
        timeout_ms=args.fixture_timeout_ms,
        tmpfs_bytes=args.tmpfs_bytes,
        child_log_cap_bytes=args.child_log_cap_bytes,
    )
    archive = args.archive.resolve(strict=True)
    target = args.plan_file
    if (
        target.parent.resolve(strict=True) != archive
        or not re.fullmatch(
            r"uid-route-plan-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*\.json", target.name
        )
        or target.exists()
        or target.is_symlink()
        or target.is_junction()
    ):
        raise ValueError(
            "plan must be a fresh explicitly named sibling in the frozen archive"
        )
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(plan, sort_keys=True, indent=2) + "\n")
    print(
        json.dumps(
            {
                "prepared_only": True,
                "plan": str(target),
                "sha256": sha(target),
                "head": plan["head"],
                "native": 0,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
