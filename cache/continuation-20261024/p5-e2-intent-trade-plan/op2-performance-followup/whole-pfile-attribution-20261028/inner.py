"""Official resource-governed snapshot; exactly one cold child, no install/download."""
import os
import platform
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import frozen, gate_module, inventory, packet, read, require, save, sha

def main():
    here, out, source, work = Path("/harness"), Path("/evidence"), Path("/src"), Path("/work")
    expected_bundle = sys.argv[1]
    bundle, payload = packet(here, expected_bundle)
    manifest = frozen(payload, "/archive")
    gate = gate_module(source)
    require((platform.python_version(), sys.platform, platform.machine(), os.geteuid()) == ("3.14.8", "linux", "x86_64", 1000), "native inner runtime")
    require(inventory(source) == manifest["files"], "mounted source namespace")
    snapshot = gate.snapshot(source, work)
    require(inventory(work) == manifest["files"] and snapshot["files"] == 1570 and snapshot["skipped"] == 0, "exact original snapshot")
    for name in gate.IMAGE_LOCKS:
        require(sha(Path("/opt/locks") / name) == manifest["files"][name], "image/source lock identity")
    env = gate.child_environment({**gate.LEG_ENVIRONMENTS["B"], "LC_ALL": "C", "PYTHONHASHSEED": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPYCACHEPREFIX": "/scratch/whole-pfile-pyc", "HYPOTHESIS_PROFILE": "dev"})
    request = {"bundle_sha256": expected_bundle, "source_files": manifest["files"], "pruned_directories": sorted(gate.PRUNED_DIRECTORIES)}
    save(out / "child-request.json", request)
    command = [gate.VENV_PYTHON, "-B", "-X", "utf8", str(here / "child.py"), str(out / "child-request.json")]
    save(out / "child-command.json", {"argv": command, "environment": env, "children": 1, "offline_install": False, "project_origin": "exact snapshot sys.path; no editable installation"})
    code, error = None, None
    try:
        with (out / "child.stdout.log").open("xb") as stdout, (out / "child.stderr.log").open("xb") as stderr:
            code = subprocess.run(command, cwd=work, env=env, stdout=stdout, stderr=stderr, timeout=600, check=False).returncode
    except BaseException as exc:
        error = {"class": type(exc).__name__, "message": str(exc)}
    child = read(out / "child-result.json") if (out / "child-result.json").is_file() else None
    try:
        frozen(payload, "/archive")
        require(inventory(source) == manifest["files"] and inventory(work) == manifest["files"], "source/private identity after child")
        packet(here, expected_bundle)
    except BaseException as exc:
        error = error or {"class": type(exc).__name__, "message": str(exc)}
    status = "WHOLE_PFILE_PROFILE_DIAGNOSTIC_COMPLETE_NO_ACCEPTANCE"
    if error or code != 0 or not isinstance(child, dict) or child.get("status") != status:
        status = "DIAGNOSTIC_REFUSED"
    result = {"status": status, "source_head": payload["source_head"], "native_subprocess_launches": 1, "child_exit": code, "error": error, "snapshot": snapshot, "child_result_sha256": sha(out / "child-result.json") if child else None, "bundle_sha256": expected_bundle, "acceptance": False, "source_after_exact": error is None}
    save(out / "native-result.json", result)
    print("LINUX-GATE-RESULT " + __import__("json").dumps({**result, "native_result_sha256": sha(out / "native-result.json")}), flush=True)
    return 0 if status == "WHOLE_PFILE_PROFILE_DIAGNOSTIC_COMPLETE_NO_ACCEPTANCE" else 3

if __name__ == "__main__":
    raise SystemExit(main())
