"""Root-only e996 prefix ADMIN proposal. Author never invokes main/RouterLink."""

# ruff: noqa: INP001, S102, T201 -- Standalone CACHE workflow; exact frozen Gate loader and bounded JSON administrative receipts.

import argparse
import base64
import hashlib
import importlib.util
import json
import re
import shlex
import stat
import sys
import zlib
from pathlib import Path
from typing import Any

OUT = Path(__file__).resolve().parent
FROZEN = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/frozen/DIAG-P5-H3-KEYED-E99601-NATIVE")
RUN = "DIAG-P5-H3-KEYED-E99601-NATIVE--role-39bad6e1fc1e28d9959fb2e39eddbcd3"
GATE_SHA = "6053afd571cf79b1fd403e9b0a8913fd2f04955f1eed8f1bd648486efc344916"
NATIVE = OUT / "prefix_native.py"


def canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def command(phase: str, census_sha: str | None = None, *, remaining: bool = False) -> str:
    """Pure rendering. This function neither opens a link nor executes target code."""
    if phase not in {"census", "delete"} or (phase == "census") != (census_sha is None):
        raise ValueError("CLOSED_PHASE")
    if census_sha is not None and re.fullmatch("[0-9a-f]{64}", census_sha) is None:
        raise ValueError("CENSUS_SHA")
    raw = NATIVE.read_bytes()
    encoded = base64.b64encode(zlib.compress(raw, 9)).decode("ascii")
    bootstrap = (
        "import base64,zlib;exec(compile(zlib.decompress(base64.b64decode("
        + repr(encoded)
        + ")), '<e996-prefix-admin>', 'exec'))"
    )
    return shlex.join(
        (
            "exec",
            "/usr/local/bin/python3.14",
            "-I",
            "-S",
            "-B",
            "-c",
            bootstrap,
            phase,
            census_sha or "-",
            hashlib.sha256(raw).hexdigest(),
            "remaining" if remaining else "full",
        )
    )


def validate_remaining(state: dict[str, Any], baseline: dict[str, Any]) -> None:
    """Actual surviving subset, no imported A390/readonly census or guessed outcome."""
    stable = (
        "format",
        "run",
        "target",
        "namespace_identity",
        "prefix",
        "boot",
        "namespaces",
        "owner",
        "retirement_sha256",
        "program_sha256",
        "original_case_failed",
        "native_case_accepted",
        "phase_accepted",
    )
    if (
        baseline.get("view") != "full"
        or state.get("view") != "remaining"
        or any(state.get(key) != baseline.get(key) for key in stable)
    ):
        raise ValueError("ORIGINAL_FULL_ADMIN_BASELINE_REQUIRED")
    before, current = baseline["entries"], state["entries"]
    if not set(current) <= set(before) or state["prefix_stat"][:5] != baseline["prefix_stat"][:5]:
        raise ValueError("NEW_OR_REPLACED_ENTRY")
    original_groups = {
        tuple(row["identity"]): set(row["paths"]) for row in baseline["inode_groups"]
    }
    for name, row in current.items():
        old = before[name]
        if stat.S_ISDIR(old[2]):
            okay = row[:5] == old[:5]
        elif old[5] == 1:
            okay = row == old
        else:
            group = original_groups[tuple(old[:2])]
            survivors = group & set(current)
            okay = row[:5] == old[:5] and row[6:8] == old[6:8] and row[5] == len(survivors)
            if len(survivors) == len(group):
                okay = okay and row == old
        if not okay:
            raise ValueError("REMAINING_METADATA_NOT_OWNED_SUBSET")


def own_file(path: Path) -> bytes:
    if path.is_symlink() or path.is_junction() or not path.resolve().is_relative_to(OUT.resolve()):
        raise ValueError("OWN_ADMIN_ARTIFACT_ONLY")
    return path.read_bytes()


def main() -> None:  # noqa: C901, PLR0912, PLR0915 -- One closed Root census/explicit-ACK protocol.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("census", "delete"))
    parser.add_argument("--evidence", default="prefix-census-r1")
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--ack", type=Path)
    args = parser.parse_args()
    if re.fullmatch("[a-z0-9-]{1,64}", args.evidence) is None or (args.phase == "census") != (
        args.ack is None
    ):
        raise ValueError("CLOSED_EVIDENCE_AND_EXPLICIT_ROOT_ACK_REQUIRED")
    evidence = OUT / args.evidence
    if evidence.is_symlink() or evidence.is_junction():
        raise ValueError("OWN_EVIDENCE_DIRECTORY_ONLY")
    program_sha = hashlib.sha256(NATIVE.read_bytes()).hexdigest()
    source_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    baseline = None
    baseline_sha = None
    if args.baseline is not None:
        raw = own_file(args.baseline)
        baseline = json.loads(raw)
        baseline_sha = hashlib.sha256(raw).hexdigest()
        if (
            canonical(baseline) != raw
            or baseline.get("run") != RUN
            or baseline.get("program_sha256") != program_sha
            or baseline.get("view") != "full"
        ):
            raise ValueError("CURRENT_PROGRAM_REAL_FULL_BASELINE_REQUIRED")
    digest = None
    if args.phase == "census":
        evidence.mkdir(exist_ok=False)
    else:
        raw = own_file(evidence / "administrative-census.json")
        state = json.loads(raw)
        if (
            canonical(state) != raw
            or state.get("run") != RUN
            or state.get("program_sha256") != program_sha
            or (state.get("view") == "remaining") != (baseline is not None)
        ):
            raise ValueError("ACTUAL_CURRENT_CENSUS_REQUIRED")
        if baseline is not None:
            validate_remaining(state, baseline)
        digest = hashlib.sha256(raw).hexdigest()
        expected = {
            "format": "p5.e996-prefix-admin-ack.v1",
            "run": RUN,
            "prefix": "/run/trader-sbox",
            "identity": [21, 17828927],
            "census_sha256": digest,
            "program_sha256": program_sha,
            "source_sha256": source_sha,
            "baseline_sha256": baseline_sha,
            "action": "dispose-only-actual-owned-prefix",
            "native_case_accepted": False,
            "phase_accepted": False,
        }
        if own_file(args.ack) != canonical(expected):
            raise ValueError("EXACT_ROOT_ADMIN_ACK_REFUSED")
    path = FROZEN / "scripts/linux_gate.py"
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != GATE_SHA:
        raise ValueError("ORIGINAL_FROZEN_GATE_CHANGED")
    spec = importlib.util.spec_from_file_location("_e996_host_prefix_admin", path)
    if spec is None:
        raise ValueError("ORIGINAL_HOST_LOADER")
    gate: Any = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = gate
    exec(compile(raw, str(path), "exec"), gate.__dict__)
    link = gate.RouterLink.default("test3")
    gate.check_target(link, evidence)
    code, output = link.remote(
        command(args.phase, digest, remaining=baseline is not None),
        cwd=evidence,
        log=evidence / (args.phase + ".log"),
    )
    result = {
        "exit": code,
        "target": "test3",
        "run": RUN,
        "phase": args.phase,
        "program_sha256": program_sha,
        "host_source_sha256": source_sha,
        "native_case_accepted": False,
        "phase_accepted": False,
    }
    (evidence / (args.phase + "-receipt.json")).write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    if code:
        raise SystemExit(code)
    if args.phase == "census":
        lines = [
            line.removeprefix("E996-PREFIX-ADMIN-CENSUS ")
            for line in output.splitlines()
            if line.startswith("E996-PREFIX-ADMIN-CENSUS ")
        ]
        if len(lines) != 1:
            raise ValueError("ONE_ACTUAL_COMPLETE_CENSUS_REQUIRED")
        state = json.loads(lines[0])
        if state.get("program_sha256") != program_sha or state.get("run") != RUN:
            raise ValueError("CURRENT_ACTUAL_CENSUS_GRAMMAR")
        if baseline is not None:
            validate_remaining(state, baseline)
        (evidence / "administrative-census.json").write_bytes(canonical(state))
        result["census_sha256"] = hashlib.sha256(canonical(state)).hexdigest()
        result["entries"] = len(state["entries"])
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
