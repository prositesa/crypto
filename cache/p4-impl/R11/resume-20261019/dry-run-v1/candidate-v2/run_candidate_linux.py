"""Unadopted cache-only Linux prototype; never a full or authoritative gate.

Proposal only until root reviews it. Running without --execute-prototype makes
no Docker call. This runner never selects, stops or removes another container.
"""

import argparse
import hashlib
import importlib.util
import json
import platform
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

HOST_ROOT = Path("C:/Users/NSDAA/CRYPTO")
RELATIVE = Path(".cache/p4-impl/R11/resume-20261019/dry-run-v1/candidate-v2")
BASELINE = Path(".cache/p4-impl/R11/resume-20261019/mapped-economics-v1/fullgate-before.json")
IMAGE = "trader-linux-test:c4c2f8cdce5c"
ENGINE_SHA = "50f7c4771c974e4131a4e24765c16999e1822b55705b07d53e6b56c447f6e419"
TEST_SHA = "d2c58ca87d2f845ad73b542ef46755998b46425591ad20ced1c93d7b99934d33"
MARKER = "CRYPTO-CACHE-PREVIEW-LINUX-RESULT "
EXPECTED_TRACKED = 961


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def candidate_pins(here: Path) -> dict[str, str]:
    pins = {name: sha(here / name) for name in ("engine.py", "test_engine_app.py")}
    if pins != {"engine.py": ENGINE_SHA, "test_engine_app.py": TEST_SHA}:
        raise RuntimeError("frozen cache candidate bytes differ")
    return pins


def source_pins(root: Path, expected: dict[str, str]) -> dict[str, str]:
    # A failed/unreadable path raises; it never becomes an empty inventory.
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True
    )
    tracked = {name.decode("utf-8") for name in listed.stdout.split(b"\0") if name}
    if len(expected) != EXPECTED_TRACKED or tracked != set(expected):
        raise RuntimeError("tracked path set differs from original 961-file gate freeze")
    pins = {name: sha(root / name) for name in sorted(expected)}
    if pins != expected:
        raise RuntimeError("tracked bytes differ from original full-gate freeze")
    return pins


def inside() -> int:
    # Only /scratch is writable. No HOME or environment variable is modified.
    root, scratch = Path("/src"), Path("/scratch")
    here = root / RELATIVE
    pins = candidate_pins(here)
    if sys.platform != "linux" or sys.executable != "/opt/venv/bin/python":
        raise RuntimeError("unexpected prototype interpreter/platform")
    (scratch / "tmp").mkdir()
    tempfile.tempdir = str(scratch / "tmp")
    sys.path[:0] = [str(root / "src"), str(root)]
    import trader.risk

    spec = importlib.util.spec_from_file_location("trader.risk.engine", here / "engine.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("cache candidate cannot be loaded")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    trader.risk.engine = module
    spec.loader.exec_module(module)
    import pytest

    class ScratchStorage:
        def pytest_configure(self, config: object) -> None:
            # Configure after pytest has installed its plugin assertion hooks.
            from hypothesis.configuration import set_hypothesis_home_dir

            set_hypothesis_home_dir(scratch / "hypothesis")

    report_path = scratch / "pytest-report.json"
    args = [
        "-c", str(root / "pyproject.toml"),
        "-p", "scripts.linux_gate",
        "--linux-gate-report", str(report_path),
        "-q", "--tb=short",
        "-o", "verbosity_assertions=2",
        "-o", "cache_dir=" + str(scratch / "pytest-cache"),
        "--basetemp=" + str(scratch / "basetemp"),
        str(here / "test_engine_app.py"),
    ]
    result = int(pytest.main(args, plugins=[ScratchStorage()]))
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else None
    import resource

    document = {
        "kind": "UNADOPTED_CACHE_ONLY_LINUX_PROTOTYPE",
        "authoritativeLinuxGate": False,
        "exit": result,
        "python": sys.version,
        "executable": sys.executable,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "maxRssKiB": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "engineOrigin": str(module.__file__),
        "candidatePins": pins,
        "candidatePinsAfter": candidate_pins(here),
        "pytestArgs": args,
        "pytestReport": report,
    }
    # Emit the full scratch-only report BEFORE --rm removes the container.
    print("\n" + MARKER + json.dumps(document, separators=(",", ":")), flush=True)
    return result


def outside(out_name: str) -> int:
    root, here = HOST_ROOT, Path(__file__).resolve().parent
    if here != (root / RELATIVE).resolve():
        raise RuntimeError("runner must remain in the original shared checkout cache")
    if Path(out_name).name != out_name or out_name in {"", ".", ".."}:
        raise ValueError("output must be one fresh child directory name")
    expected = json.loads((root / BASELINE).read_text(encoding="utf-8"))["pins"]
    pins_before = source_pins(root, expected)
    cache_before = candidate_pins(here)
    out = here / out_name
    out.mkdir(exist_ok=False)
    write_json(out / "tracked-before.json", {
        "baseline": str(BASELINE), "baselineSha256": sha(root / BASELINE), "pins": pins_before
    })
    receipt = {
        "kind": "UNADOPTED_CACHE_ONLY_LINUX_PROTOTYPE",
        "authoritativeLinuxGate": False,
        "requestedLocalImage": IMAGE,
        "candidatePins": cache_before,
        "trackedCount": len(pins_before),
        "rootSourceBytesUnchanged": False,
        "prototypeExpected30Pass": False,
        "runnerSha256": sha(Path(__file__)),
        "noSourceOrGateSlotMutation": True,
    }
    code = 1
    try:
        inspect_command = ["docker", "image", "inspect", IMAGE, "--format", "{{.Id}}"]
        inspected = subprocess.run(inspect_command, cwd=root, capture_output=True, check=False)
        (out / "image-inspect.stdout.txt").write_bytes(inspected.stdout)
        (out / "image-inspect.stderr.txt").write_bytes(inspected.stderr)
        receipt["imageInspectCommand"] = inspect_command
        receipt["imageInspectExit"] = inspected.returncode
        image_id = inspected.stdout.decode("ascii", errors="strict").strip()
        if inspected.returncode or not image_id.startswith("sha256:") or len(image_id) != 71:
            raise RuntimeError("required existing local image is unavailable; no pull attempted")
        receipt["actualImageId"] = image_id
        name = "crypto-cache-preview-" + uuid.uuid4().hex[:12]
        command = [
            "docker", "run", "--rm", "--init", "--pull=never",
            "--name", name,
            "--label", "crypto.cache-preview.prototypeonly=true",
            "--platform", "linux/amd64",
            "--network=none", "--user", "1000:1000",
            "--read-only", "--memory=384m", "--memory-swap=384m",
            "--cpus=0.5", "--pids-limit=128",
            "--tmpfs", "/scratch:rw,nosuid,nodev,mode=1777,size=96m",
            "--mount", "type=bind,source=" + str(root) + ",target=/src,readonly",
            "--workdir", "/scratch",
            "--entrypoint", "/opt/venv/bin/python",
            image_id, "-I", "-B", "/src/" + RELATIVE.as_posix() + "/run_candidate_linux.py",
            "--inside",
        ]
        receipt["containerName"] = name
        receipt["command"] = command
        completed = subprocess.run(command, cwd=root, capture_output=True, check=False)
        (out / "stdout.txt").write_bytes(completed.stdout)
        (out / "stderr.txt").write_bytes(completed.stderr)
        receipt["containerExit"] = completed.returncode
        lines = completed.stdout.decode("utf-8", errors="replace").splitlines()
        markers = [line.removeprefix(MARKER) for line in lines if line.startswith(MARKER)]
        receipt["resultMarkerCount"] = len(markers)
        if len(markers) != 1:
            raise RuntimeError("prototype emitted no unique full result; not a pass")
        observed = json.loads(markers[0])
        write_json(out / "inner-result.json", observed)
        report = observed.get("pytestReport")
        receipt["pytestReport"] = report
        receipt["prototypeExpected30Pass"] = bool(
            completed.returncode == 0 and observed.get("exit") == 0
            and isinstance(report, dict) and report.get("exit_status") == 0
            and report.get("outcomes") == {"passed": 30} and report.get("deselected") == 0
            and not report.get("failures") and not report.get("skips")
            and observed.get("candidatePins") == cache_before
            and observed.get("candidatePinsAfter") == cache_before
        )
        code = 0 if receipt["prototypeExpected30Pass"] else 1
    finally:
        # Preserve evidence even if inspection/run/marker parsing fails.
        try:
            pins_after = source_pins(root, expected)
            write_json(out / "tracked-after.json", {"pins": pins_after})
            receipt["rootSourceBytesUnchanged"] = pins_after == pins_before
            receipt["candidatePinsAfter"] = candidate_pins(here)
        finally:
            for name in ("stdout.txt", "stderr.txt", "inner-result.json"):
                path = out / name
                if path.is_file():
                    receipt[name + "Sha256"] = sha(path)
            write_json(out / "receipt.json", receipt)
    print(json.dumps(receipt, indent=2))
    return code


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--execute-prototype", action="store_true")
    parser.add_argument("--output", default="prototype-linux-0001")
    options = parser.parse_args()
    if options.inside:
        raise SystemExit(inside())
    if not options.execute_prototype:
        parser.error("proposal only: root must review before passing --execute-prototype")
    raise SystemExit(outside(options.output))
