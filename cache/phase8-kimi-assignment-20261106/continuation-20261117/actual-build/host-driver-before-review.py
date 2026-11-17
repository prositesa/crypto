"""Reviewed host wrapper for source-qualified native Linux offline artifact preparation.

This never runs a vendor executable. Root must hold the resource lease before invocation.
No defaults permit accidentally reusing a stale source or old pre-gate receipt.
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


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git(source, *args):
    return subprocess.check_output(["git", "-C", str(source), *args]).decode("utf-8").strip()


def identity(source):
    names = subprocess.check_output(["git", "-C", str(source), "ls-files", "-z"]).decode("utf-8").split("\0")
    return {"head": git(source, "rev-parse", "HEAD"), "tree": git(source, "rev-parse", "HEAD^{tree}"),
            "index_sha256": hashlib.sha256(git(source, "ls-files", "-s").encode()).hexdigest(),
            "status": git(source, "status", "--porcelain"),
            "files": {name: sha(source/name) for name in names if name}}


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--pregate-result", type=Path, required=True)
    parser.add_argument("--pregate-log", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--label", required=True)
    args = parser.parse_args()
    source = args.source.resolve()
    output = args.output.resolve()
    if not source.is_relative_to(ROOT / ".claude/worktrees"):
        raise RuntimeError("OWNED_FROZEN_WORKTREE_REQUIRED")
    if not output.is_relative_to(ROOT / ".cache/phase8-kimi-assignment-20261106/continuation-20261117/actual-build"):
        raise RuntimeError("OWNED_OUTPUT_REQUIRED")
    if subprocess.run(["git", "-C", str(source), "symbolic-ref", "-q", "HEAD"], capture_output=True).returncode == 0:
        raise RuntimeError("DETACHED_SOURCE_REQUIRED")
    before = identity(source)
    if before["head"] != args.head or before["status"]:
        raise RuntimeError("SOURCE_IDENTITY_REQUIRED")
    pg = json.loads(args.pregate_result.read_text(encoding="utf-8"))
    if pg.get("source") != args.head or pg.get("exit_code") != 0 or pg.get("identical") is not True:
        raise RuntimeError("CURRENT_GREEN_PREGATE_REQUIRED")
    if sha(args.pregate_log) != pg.get("log_sha256") or "PREGATE GREEN (static)" not in args.pregate_log.read_text(encoding="utf-8"):
        raise RuntimeError("PREGATE_LOG_IDENTITY_REQUIRED")
    # Check resource contention without creating a container or taking another owner's lease.
    labels = subprocess.check_output(["docker", "ps", "--format", '{{.Label "trader.linux-gate.label"}}']).decode("utf-8")
    if any(label.strip().startswith("GATE-P6-") for label in labels.splitlines()):
        raise RuntimeError("P6_FULL_GATE_OWNS_RESOURCES")
    if output.exists():
        raise RuntimeError("NEW_OUTPUT_REQUIRED")
    gatefile = source / "scripts/linux_gate.py"
    pins = {str(path): sha(path) for path in (gatefile, DRIVER, Path(__file__), args.pregate_result, args.pregate_log)}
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
    output.mkdir()
    mounts = (gate.source_mount(source), gate.Mount(target=gate.SCRATCH),
              gate.Mount(target="/p8-input", source=str(ROOT/".cache/p8-cli-artifacts"), kind="bind", readonly=True),
              gate.Mount(target="/agy-input", source=str(ROOT/".cache/continuation-20261024/phase8-gemini-continuation/artifact-20261030"), kind="bind", readonly=True),
              gate.Mount(target="/p8-tools", source=str(DRIVER.parent), kind="bind", readonly=True),
              gate.Mount(target="/p8-out", source=str(output), kind="bind"))
    command = gate.inner_command("run", rest=(gate.VENV_PYTHON, "-I", "/p8-tools/p8_actual_build.py"))
    container = gate.ContainerSpec(image=tag, command=command, network=False, mounts=mounts, labels=gate._labels(args.label, "run"))
    record = output/"HOST_RECEIPT.json"
    receipt = {"status":"STARTED", "before":before, "pins":pins, "image":tag, "image_id":image_id,
               "network":False, "provider_program_executed":False, "label":args.label}
    write(record, receipt)
    code = 1
    try:
        code = gate._single("run", container, args.label, gate.PYTEST_TIMEOUT_S)
    finally:
        after = identity(source)
        receipt.update({"exit":code, "after":after, "source_unchanged":before == after,
                        "pins_unchanged":all(sha(Path(p)) == value for p,value in pins.items()),
                        "image_unchanged":gate._image_id(tag) == image_id, "status":"TERMINAL"})
        write(record, receipt)
    if code or before != after or not receipt["pins_unchanged"] or not receipt["image_unchanged"]:
        raise SystemExit(code or 1)
    result = json.loads((output/"RESULT.json").read_text(encoding="utf-8"))
    if result.get("status") != "PASS" or result.get("provider_executed") is not False or result.get("installed") is not False:
        raise RuntimeError("OFFLINE_RESULT_REQUIRED")


if __name__ == "__main__":
    main()
