"""Root-reviewed prospective metadata repair using original Gate RouterLink.

Author only renders and checks source. No target command runs on import or render.
Root must first retire the original namespace and explicitly ACK a fresh observation.
"""

from __future__ import annotations

import argparse
import ast
import base64
import hashlib
import importlib.util
import json
import shlex
import subprocess
import sys
import zlib
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from types import ModuleType

AREA = Path(__file__).resolve().parent
ROOT = Path("C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO")
RUN = "DIAG-P5-H3-GATE-A39083-NATIVE--role-5ecc9859ac6c2ed00caed8ef2b109640"
IMAGE_SHA256 = "bd45de8ef26c94aa18c7ab685bcf4187323a955d4b14b58479bfb1d0937f5f6b"
IMAGE_PROOF_SHA256 = "c07109d8553ce8a24a722594ffff809490ff9b85bb22b0eab32f3641f8ae3d92"
EXPECTED_BAD_PARENTS = {
    "/usr": {"dev": 21, "ino": 1705640, "from_mode": "0777", "to_mode": "0755"},
    "/usr/local": {"dev": 21, "ino": 1705641, "from_mode": "0777", "to_mode": "0755"},
}
BAD_DIRECTORY_MODE = 0o40777
HEX_SIZE = 64
WINDOWS_COMMAND_LIMIT = 32767


def canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def native_bytes() -> bytes:
    proof = (AREA / "image-parent-modes.json").read_bytes()
    if hashlib.sha256(proof).hexdigest() != IMAGE_PROOF_SHA256:
        raise ValueError("ACTUAL_IMAGE_HEADER_EVIDENCE_REQUIRED")
    raw = (AREA / "native_parent_repair.py").read_bytes()
    ast.parse(raw, filename="native_parent_repair.py")
    return raw


def command(phase: str, ack: str | None = None) -> str:
    """Generate a command only. This function never opens a link or executes it."""
    if phase not in {"observe", "restore"} or (phase == "observe") != (ack is None):
        raise ValueError("CLOSED_PHASE_AND_ROOT_ACK_REQUIRED")
    if ack is not None and (
        len(ack) != HEX_SIZE or any(ch not in "0123456789abcdef" for ch in ack)
    ):
        raise ValueError("EXACT_PARENT_STATE_ACK_REQUIRED")
    encoded = base64.b64encode(zlib.compress(native_bytes(), 9)).decode("ascii")
    bootstrap = (
        "import base64,zlib;exec(compile(zlib.decompress(base64.b64decode("
        + repr(encoded)
        + ")), '<canonical-parent-repair>', 'exec'))"
    )
    return shlex.join(
        ("exec", "/usr/local/bin/python3.14", "-I", "-S", "-B", "-c", bootstrap, phase, ack or "-")
    )


def gate_module() -> ModuleType:
    path = ROOT / "scripts/linux_gate.py"
    spec = importlib.util.spec_from_file_location("_p5_original_parent_host_gate", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("ORIGINAL_GATE_UNAVAILABLE")
    gate = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = gate
    spec.loader.exec_module(gate)
    return gate


def render_budget() -> dict[str, object]:
    """Pure local argv generation, with no RouterLink.remote/check_target invocation."""
    gate = gate_module()
    target = gate.router_target(name="test3")
    native = command("observe")
    argv = gate.ssh_argv(target, "C:/Windows/System32/OpenSSH/ssh.exe", gate.remote_command(native))
    windows_units = len(subprocess.list2cmdline(argv).encode("utf-16-le")) // 2 + 1
    # Both phase names have seven ASCII bytes; an actual restore replaces '-' by64 hex.
    prospective_units = windows_units + HEX_SIZE - 1
    if prospective_units >= WINDOWS_COMMAND_LIMIT:
        raise ValueError("PROSPECTIVE_SSH_ARGV_TOO_LONG")
    return {
        "status": "GENERATED_LOCALLY_NOT_INVOKED",
        "target": "test3",
        "native_source_bytes": len(native_bytes()),
        "native_source_sha256": hashlib.sha256(native_bytes()).hexdigest(),
        "observe_remote_command_utf8_bytes": len(native.encode("utf-8")),
        "observe_windows_argv_utf16_units_including_nul": windows_units,
        "prospective_restore_argv_units_for_actual64hex_ack": prospective_units,
        "windows_command_limit": WINDOWS_COMMAND_LIMIT,
        "native_timer_seconds": 2,
        "native_timer_contract": (
            "original _timer armed once; original _role_active throughout; no renewal"
        ),
        "transport_timeout_seconds": gate.QUICK_TIMEOUT_S,
        "original_transport_timeout_unchanged": True,
        "target_operations_executed": False,
    }


def observation(path: Path) -> tuple[bytes, dict[str, Any]]:
    if path.is_symlink() or path.is_junction():
        raise ValueError("OBSERVATION_LINK_REFUSED")
    raw = path.read_bytes()
    value = json.loads(raw)
    if type(value) is not dict or canonical(value) != raw:
        raise ValueError("ACTUAL_CANONICAL_OBSERVATION_REQUIRED")
    state = value.get("parent_state")
    if (
        value.get("format") != "p5.canonical-image-parent-report.v1"
        or value.get("phase") != "observe"
        or type(state) is not dict
        or state.get("run") != RUN
        or state.get("target") != "test3"
        or state.get("image_sha256") != IMAGE_SHA256
        or state.get("image_proof_sha256") != IMAGE_PROOF_SHA256
        or state.get("approved_measured_bad_set") != EXPECTED_BAD_PARENTS
        or value.get("effects") != []
        or value.get("native_case_accepted") is not False
        or value.get("phase_accepted") is not False
    ):
        raise ValueError("ACTUAL_CLOSED_OBSERVATION_REFUSED")
    parents = state.get("parents")
    if type(parents) is not dict:
        raise ValueError("ACTUAL_PARENT_MAP_REQUIRED")
    observed_bad = {
        name: expected
        for name, expected in EXPECTED_BAD_PARENTS.items()
        if name in parents and parents[name].get("st_mode") == BAD_DIRECTORY_MODE
    }
    if state.get("expected_bad_set") != observed_bad:
        raise ValueError("EXACT_OBSERVED_BAD_SUBSET_REQUIRED")
    digest = hashlib.sha256(canonical(state)).hexdigest()
    if value.get("parent_state_sha256") != digest:
        raise ValueError("OBSERVED_PARENT_STATE_DIGEST_CHANGED")
    return raw, cast("dict[str, Any]", value)


def ack_template(path: Path) -> dict[str, object]:
    """Reviewable content only; does not write an ACK or execute an effect."""
    raw, value = observation(path)
    return {
        "format": "p5.canonical-image-parent-root-ack.v1",
        "action": "fchmod-only-TWO-measured-parents-/usr-and-/usr/local-0777-to-image-0755",
        "approved_measured_bad_set": EXPECTED_BAD_PARENTS,
        "expected_bad_set": value["parent_state"]["expected_bad_set"],
        "target": "test3",
        "run": RUN,
        "observation_sha256": hashlib.sha256(raw).hexdigest(),
        "parent_state_sha256": value["parent_state_sha256"],
        "image_sha256": IMAGE_SHA256,
        "image_proof_sha256": IMAGE_PROOF_SHA256,
        "native_case_accepted": False,
        "phase_accepted": False,
    }


def invoke(
    phase: str, output: Path, *, observed: Path | None = None, root_ack: Path | None = None
) -> dict[str, Any]:
    """Root-only explicit effect boundary. Author never invokes this function."""
    if phase not in {"observe", "restore"}:
        raise ValueError("CLOSED_PHASE")
    digest = None
    if phase == "restore":
        if observed is None or root_ack is None or root_ack.is_symlink() or root_ack.is_junction():
            raise ValueError("ROOT_ACK_OF_ACTUAL_OBSERVATION_REQUIRED")
        expected = ack_template(observed)
        if root_ack.read_bytes() != canonical(expected):
            raise ValueError("ROOT_ACK_BYTES_REFUSED")
        digest = str(expected["parent_state_sha256"])
    elif observed is not None or root_ack is not None:
        raise ValueError("READONLY_PHASE_HAS_NO_ACK")
    if (
        output.is_symlink()
        or output.is_junction()
        or not output.resolve().is_relative_to(AREA.resolve())
    ):
        raise ValueError("OWN_FRESH_LOCAL_EVIDENCE_DIRECTORY_ONLY")
    output.mkdir(parents=True, exist_ok=False)
    gate = gate_module()
    link = gate.RouterLink.default("test3")
    gate.check_target(link, output)
    code, text = link.remote(command(phase, digest), cwd=output, log=output / "transport.log")
    (output / "transport.json").write_text(
        json.dumps(
            {
                "exit": code,
                "phase": phase,
                "native_source_sha256": hashlib.sha256(native_bytes()).hexdigest(),
                "qualification": False,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    if code != 0:
        raise RuntimeError("NATIVE_REFUSAL_OR_PARTIAL_EFFECT_PRESERVED_IN_TRANSPORT_LOG")
    lines = [
        line.removeprefix("CANONICAL-PARENT-REPORT ")
        for line in text.splitlines()
        if line.startswith("CANONICAL-PARENT-REPORT ")
    ]
    if len(lines) != 1:
        raise RuntimeError("ONE_ACTUAL_NATIVE_REPORT_REQUIRED")
    raw = lines[0].encode("ascii")
    body = json.loads(raw)
    if (
        type(body) is not dict
        or canonical(body) != raw
        or body.get("phase") != phase
        or body.get("native_case_accepted") is not False
        or body.get("phase_accepted") is not False
    ):
        raise RuntimeError("NATIVE_REPORT_GRAMMAR_REFUSED")
    with (output / "report.json").open("xb") as saved:
        saved.write(raw)
    return cast("dict[str, Any]", body)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("render", "ack-template", "observe", "restore"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--observation", type=Path)
    parser.add_argument("--root-ack", type=Path)
    args = parser.parse_args()
    if args.phase == "render":
        print(json.dumps(render_budget(), indent=2))
    elif args.phase == "ack-template":
        if args.observation is None:
            raise ValueError("ACTUAL_OBSERVATION_PATH_REQUIRED")
        print(canonical(ack_template(args.observation)).decode("ascii"))
    else:
        if args.output is None:
            raise ValueError("OWN_EVIDENCE_DIRECTORY_REQUIRED")
        print(
            json.dumps(
                invoke(args.phase, args.output, observed=args.observation, root_ack=args.root_ack),
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
