"""Local static compilation, raw checks and fixed review pins; no Linux/native effects."""

from __future__ import annotations

# ruff: noqa: INP001, S603, T201 -- Local development checks using fixed executable argv.
import ast
import hashlib
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
READ = A.parent / "p7-test2-ttl-held-custody-20261125"
P6 = C / ".cache/integration/p6-core-portal-held-custody-01a20b61"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "p7_fixed_effect_preparation", A / "dispose_once.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Local host source unavailable")
    host = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = host
    spec.loader.exec_module(host)
    return host


def main() -> int:
    output = A / "static-p2-r1"
    output.mkdir(exist_ok=False)
    files = [
        A / name
        for name in (
            "native_disposition.py",
            "dispose_once.py",
            "disposition_selfcheck.py",
            "run_linux_controls.py",
            "prepare_packet.py",
            "p2_causal_selfcheck.py",
            "run_p2_causal_controls.py",
        )
    ]
    for path in [*files, A / "namespace_mechanics.py", A / "native_readonly_probe.py"]:
        ast.parse(path.read_bytes(), filename=str(path))
    host = load()
    program = host.native_source()
    compile(program, "FIXED_P7_NATIVE_PROGRAM_STATIC_ONLY", "exec")
    (A / "NATIVE_PROGRAM.py.txt").write_bytes(program)
    checks = []
    for index, argv in enumerate(
        (
            [str(C / ".venv/Scripts/ruff.exe"), "check", "--no-cache", *map(str, files)],
            [
                str(C / ".venv/Scripts/ruff.exe"),
                "format",
                "--check",
                "--no-cache",
                *map(str, files),
            ],
            [
                str(C / ".venv/Scripts/mypy.exe"),
                "--cache-dir",
                str(A / "mypy-cache"),
                *map(str, files),
            ],
        )
    ):
        started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        result = subprocess.run(argv, cwd=C, capture_output=True, check=False, timeout=60)
        ended = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        log = output / f"check-{index + 1}.txt"
        log.write_bytes(result.stdout + b"\nSTDERR\n" + result.stderr)
        checks.append(
            {
                "command": argv,
                "exit": result.returncode,
                "started_utc": started,
                "ended_utc": ended,
                "log": str(log),
                "sha256": sha(log),
            }
        )
    write(
        output / "STATIC.json",
        {
            "AST_and_composed_program_compile": "GREEN",
            "checks": checks,
            "files": {p.name: sha(p) for p in files},
            "scope": "WINDOWS_LOCAL_DEVELOPMENT_STATIC_ONLY_NO_WORKFLOW_OR_PRODUCT_EXECUTION",
        },
    )
    if any(row["exit"] != 0 for row in checks):
        print(json.dumps({"status": "STATIC_RED", "evidence": str(output / "STATIC.json")}))
        return 1
    if (A / "actual-p7-public-facts.json").read_bytes() != (
        READ / "observation/public-facts.json"
    ).read_bytes():
        raise RuntimeError("P7 raw public facts copy changed")
    reuse = json.loads((READ / "ORIGINAL13_REUSE_PROOF.json").read_bytes())
    for key in ("original_review", "original_control_result"):
        if sha(Path(reuse[key]["path"])) != reuse[key]["sha256"]:
            raise RuntimeError("Original13 input proof changed")
    if (
        sha(Path(reuse["original_control_result"]["archive"]))
        != reuse["original_control_result"]["archive_sha256"]
    ):
        raise RuntimeError("Original13 archive proof changed")
    for name, origin in (
        ("namespace_mechanics.py", P6 / "v4-r3-disposition/namespace_mechanics.py"),
        ("native_readonly_probe.py", READ / "native_readonly_probe.py"),
        ("original_namespace_source.txt", READ / "original_namespace_source.txt"),
    ):
        if (A / name).read_bytes() != origin.read_bytes():
            raise RuntimeError("Reused mechanical source changed")
    write(
        A / "REUSE_PROOF.json",
        {
            "scope": "MECHANICS_ONLY_NO_P6_OBSERVATION_OR_EFFECT_AUTHORITY_OR_REPLAY",
            "original13_proof_path": str(READ / "ORIGINAL13_REUSE_PROOF.json"),
            "original13_proof_sha256": sha(READ / "ORIGINAL13_REUSE_PROOF.json"),
            "verified_original13_control_result": reuse["original_control_result"],
            "verified_original13_review": reuse["original_review"],
            "unchanged_namespace_source_sha256": sha(A / "original_namespace_source.txt"),
            "unchanged_namespace_mechanics_sha256": sha(A / "namespace_mechanics.py"),
            "unchanged_P7_specific_probe_sha256": sha(A / "native_readonly_probe.py"),
            "namespace_mechanics_origin": str(P6 / "v4-r3-disposition/namespace_mechanics.py"),
            "unchanged_primitive_names": reuse["native_original_definitions_AST_held"],
            "P7_raw_facts_equal_original_read": True,
        },
    )
    prior = json.loads((READ / "MANIFEST.json").read_bytes())
    names = [
        *host.INPUTS,
        "dispose_once.py",
        "disposition_selfcheck.py",
        "CONTROL_PLAN.json",
        "run_linux_controls.py",
        "prepare_packet.py",
        "REUSE_PROOF.json",
    ]
    write(
        A / "MANIFEST.json",
        {
            "format": "p7.fixed-failed-ttl-staging-disposition.preparation.v1",
            "recorded_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "source_head": host.HEAD,
            "source": str(host.SOURCE),
            "target": "test2",
            "run": host.RUN,
            "dev": 27,
            "ino": 36966953,
            "status": "P2_STATIC_GREEN_CHANGED_CAUSAL2_RUNNING_SAME_EFFECT_REVIEW_REQUIRED",
            "Linux9_applicability": "OLD_INPUT_CORE1FC33314_TEST98BC7394_ONLY_UNCHANGED_AST_REUSED",
            "changed_unknown_pair_controls": "THREE_LITERAL_CAUSAL_CONTROLS_RUNNING_SEPARATELY",
            "files": {name: sha(A / name) for name in names},
            "native_program_sha256": hashlib.sha256(program).hexdigest(),
            "native_program_bytes": len(program),
            "failed_result_sha256": prior["failed_result_sha256"],
            "creation_record_sha256": prior["creation_record_sha256"],
            "static_evidence": str(output / "STATIC.json"),
            "static_sha256": sha(output / "STATIC.json"),
            "budgets_ns": {"resource": 30_000_000_000, "namespace": 2_000_000_000},
            "fresh_root_and_kernel_guard_after_namespace_entries_retained": True,
            "postdelete_kernel_guard_timing_on_native": "UNRUN_NO_NETWORK_OR_EFFECT_PERMISSION",
            "current_DATA_hash_and_unknown_ROOT_natural_exit": (
                "MUST_BE_FRESH_AT_EFFECT_NOT_INFERRED"
            ),
            "prefix_or_DATA_effects": False,
            "real_effect_executed": False,
            "case_or_native_or_phase_acceptance": False,
        },
    )
    print(
        json.dumps(
            {
                "status": "NONFINAL_STATIC_GREEN",
                "manifest": str(A / "MANIFEST.json"),
                "sha256": sha(A / "MANIFEST.json"),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
