"""Pinned host wrapper for native Linux offline artifact preparation.

Root must hold the resource lease; every source/helper pin is checked before import or
container dispatch. Unknown terminal identity/cleanup is a nonzero result.
"""
import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
DRIVER = ROOT / "_wf/claude-85437152/p8_actual_build.py"
TIMEOUT_SECONDS = 30


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git(source, *args):
    return subprocess.check_output(["git", "-C", str(source), *args], timeout=TIMEOUT_SECONDS).decode("utf-8").strip()


def identity(source):
    names = subprocess.check_output(["git", "-C", str(source), "ls-files", "-z"], timeout=TIMEOUT_SECONDS).decode("utf-8").split("\0")
    return {"head": git(source, "rev-parse", "HEAD"), "tree": git(source, "rev-parse", "HEAD^{tree}"),
            "index_sha256": hashlib.sha256(git(source, "ls-files", "-s").encode()).hexdigest(),
            "status": git(source, "status", "--porcelain"),
            "files": {name: sha(source/name) for name in names if name}}


def write(path, value):
    temp = path.with_suffix(path.suffix + ".partial")
    temp.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def docker_labels():
    return subprocess.check_output(["docker", "ps", "--format", '{{.Label "trader.linux-gate.label"}}'], timeout=TIMEOUT_SECONDS).decode("utf-8")


def require_no_p6():
    if any(label.strip().startswith("GATE-P6-") for label in docker_labels().splitlines()):
        raise RuntimeError("P6_FULL_GATE_OWNS_RESOURCES")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--pregate-result", type=Path, required=True)
    parser.add_argument("--pregate-log", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--expected-driver-sha256", required=True)
    parser.add_argument("--expected-gate-sha256", required=True)
    parser.add_argument("--expected-self-sha256", required=True)
    args = parser.parse_args()
    source = args.source.resolve()
    output = args.output.resolve()
    if not source.is_relative_to(ROOT / ".claude/worktrees"):
        raise RuntimeError("OWNED_FROZEN_WORKTREE_REQUIRED")
    if not output.is_relative_to(ROOT / ".cache/phase8-kimi-assignment-20261106/continuation-20261117/actual-build"):
        raise RuntimeError("OWNED_OUTPUT_REQUIRED")
    gatefile = source / "scripts/linux_gate.py"
    expected = {str(DRIVER):args.expected_driver_sha256, str(gatefile):args.expected_gate_sha256,
                str(Path(__file__).resolve()):args.expected_self_sha256}
    for path, value in expected.items():
        if len(value) != 64 or any(c not in "0123456789abcdef" for c in value) or sha(Path(path)) != value:
            raise RuntimeError("REVIEWED_HELPER_PIN_REQUIRED")
    detached = subprocess.run(["git", "-C", str(source), "symbolic-ref", "-q", "HEAD"], capture_output=True, timeout=TIMEOUT_SECONDS).returncode
    if detached != 1:
        raise RuntimeError("DETACHED_SOURCE_REQUIRED")
    before = identity(source)
    if before["head"] != args.head or before["status"]:
        raise RuntimeError("SOURCE_IDENTITY_REQUIRED")
    pg = json.loads(args.pregate_result.read_text(encoding="utf-8"))
    if pg.get("source") != args.head or pg.get("exit_code") != 0 or pg.get("identical") is not True:
        raise RuntimeError("CURRENT_GREEN_PREGATE_REQUIRED")
    if sha(args.pregate_log) != pg.get("log_sha256") or "PREGATE GREEN (static)" not in args.pregate_log.read_text(encoding="utf-8"):
        raise RuntimeError("PREGATE_LOG_IDENTITY_REQUIRED")
    require_no_p6()
    if output.exists():
        raise RuntimeError("NEW_OUTPUT_REQUIRED")
    pins = {str(path): sha(path) for path in (gatefile, DRIVER, Path(__file__).resolve(), args.pregate_result, args.pregate_log)}
    spec = importlib.util.spec_from_file_location("p8_frozen_original_runner", gatefile)
    if not spec or not spec.loader:
        raise RuntimeError("GATE_IMPORT_SPEC")
    gate = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = gate
    spec.loader.exec_module(gate)
    tag, key = gate.runner_tag("amd64", source)
    if not gate._image_exists(tag):
        raise RuntimeError("QUALIFIED_IMAGE_REQUIRED")
    image_id = gate._image_id(tag)
    if not image_id.startswith("sha256:"):
        raise RuntimeError("IMAGE_IDENTITY_REQUIRED")
    # Repeat immediately before dispatch; this supplements Root's external exclusive lease.
    require_no_p6()
    if any(sha(Path(path)) != value for path, value in expected.items()):
        raise RuntimeError("REVIEWED_HELPER_CHANGED")
    output.mkdir()
    mounts = (gate.source_mount(source), gate.Mount(target=gate.SCRATCH),
              gate.Mount(target="/p8-input", source=str(ROOT/".cache/p8-cli-artifacts"), kind="bind", readonly=True),
              gate.Mount(target="/agy-input", source=str(ROOT/".cache/continuation-20261024/phase8-gemini-continuation/artifact-20261030"), kind="bind", readonly=True),
              gate.Mount(target="/p8-tools", source=str(DRIVER.parent), kind="bind", readonly=True),
              gate.Mount(target="/p8-out", source=str(output), kind="bind"))
    command = gate.inner_command("run", rest=(gate.VENV_PYTHON, "-I", "/p8-tools/p8_actual_build.py"))
    container = gate.ContainerSpec(image=tag, command=command, network=False, mounts=mounts, labels=gate._labels(args.label, "run"))
    record = output/"HOST_RECEIPT.json"
    receipt = {"status":"STARTED", "before":before, "pins":pins, "expected_pins":expected,
               "arguments":vars(args) | {key:str(value) for key,value in vars(args).items() if isinstance(value,Path)},
               "host_command":[sys.executable,*sys.argv], "container_command":list(command),
               "image":tag, "image_id":image_id, "network":False,
               "provider_program_executed":False, "label":args.label}
    write(record, receipt)
    errors = []
    code = 1
    try:
        code = gate._single("run", container, args.label, gate.PYTEST_TIMEOUT_S)
    except Exception as exc:
        errors.append({"step":"run", "error_type":type(exc).__name__})
    finally:
        def observe(name, operation):
            try:
                receipt[name] = operation()
            except Exception as exc:
                receipt[name] = None
                errors.append({"step":name, "error_type":type(exc).__name__})
        observe("after", lambda: identity(source))
        observe("pins_after", lambda: {path:sha(Path(path)) for path in pins})
        observe("image_after", lambda: gate._image_id(tag))
        def owned_containers():
            # Ask Docker for the exact label value; never stop/delete another container.
            raw = subprocess.check_output(["docker", "ps", "-a", "--filter", "label=trader.linux-gate.label=" + args.label,
                                           "--format", '{{.ID}}|{{.Label "trader.linux-gate.label"}}'], timeout=TIMEOUT_SECONDS).decode("utf-8")
            return [line for line in raw.splitlines() if line.strip()]
        observe("owned_containers_after", owned_containers)
        receipt.update({"exit":code, "source_unchanged":receipt.get("after") == before,
                        "pins_unchanged":receipt.get("pins_after") == pins,
                        "image_unchanged":receipt.get("image_after") == image_id,
                        "cleanup_proven":receipt.get("owned_containers_after") == [],
                        "status":"TERMINAL_UNKNOWN" if errors else "TERMINAL", "errors":errors})
        try:
            write(record, receipt)
        except Exception as exc:
            errors.append({"step":"write_terminal_receipt", "error_type":type(exc).__name__})
            # One separate best-effort artifact, never silently report completion.
            try:
                (output/"HOST_RECEIPT_FAILURE.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
            except Exception:
                pass
    if code or errors or not all(receipt.get(name) is True for name in ("source_unchanged","pins_unchanged","image_unchanged","cleanup_proven")):
        raise SystemExit(code or 1)
    result = json.loads((output/"RESULT.json").read_text(encoding="utf-8"))
    if result.get("status") != "PASS" or result.get("provider_executed") is not False or result.get("installed") is not False:
        raise RuntimeError("OFFLINE_RESULT_REQUIRED")


if __name__ == "__main__":
    main()
