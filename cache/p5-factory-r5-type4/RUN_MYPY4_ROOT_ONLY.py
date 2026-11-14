from __future__ import annotations
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import traceback

D = Path("C:/Users/NSDAA/CRYPTO/.cache/p5-factory-r5-type4")
MANIFEST_SHA = "1fa8e03a2a8519e6d34ac50bd0c214d0bef5a3a47772a65a4c1d15b6212b14ce"
BASE_SHA = "e5f3246283e9694d1400edcba129432b1fdeff07aecc683b8a3ae3a30c8152a2"
TOOL_SHA = "4a7ee55e6ae9d90c17bd4f6cee63a0b2b0a97b57ebad80abed09ec20e7e6ff00"
FREEZE_SHA = "1855fc989e118b0f20dbeb1641826e3adb88d85e2886c88af445177cc5174899"
PROTECTED = "deploy/router/bootstrap.toml"

def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def xp(path: Path) -> Path:
    return Path("\\\\?\\" + str(path))

def save(name: str, value: object) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    with xp(D / name).open("xb") as handle:
        handle.write(raw)
    return digest(raw)

def read_pinned(name: str, expected: str) -> object:
    raw = xp(D / name).read_bytes()
    assert digest(raw) == expected, (name, "metadata identity")
    return json.loads(raw.decode("utf-8"))

def read_public(root: Path, names: list[str]) -> dict[str, object]:
    assert PROTECTED not in names
    rows = {}
    for logical in names:
        assert logical != PROTECTED and not logical.startswith("/") and "\\" not in logical
        assert all(part not in ("", ".", "..") for part in logical.split("/"))
        # Protected NAME already rejected before this payload Path construction.
        raw = xp(root / logical).read_bytes()
        rows[logical] = {"sha256": digest(raw), "bytes": len(raw)}
    return rows

def capture(manifest: dict[str, object], base: dict[str, object], tools: dict[str, object]) -> dict[str, object]:
    base_rows = read_public(Path(base["source"]), sorted(base["files"]))
    snapshot_rows = read_public(Path(manifest["snapshot"]), sorted(manifest["files"]))
    tool_rows = {}
    for path in sorted(tools["files"]):
        raw = Path(path).read_bytes()
        tool_rows[path] = {"sha256": digest(raw), "bytes": len(raw)}
    overlays = {}
    for logical, row in sorted(manifest["overlays"].items()):
        assert logical != PROTECTED
        raw = xp(Path(row["delivery_path"])).read_bytes()
        overlays[logical] = {"sha256": digest(raw), "bytes": len(raw)}
    metadata = {}
    for name, path in (("manifest", D / "INPUT_MANIFEST_2112.json"), ("base_manifest", D / "BASE_CURRENT_2110_INPUTS.json"), ("tool_manifest", D / "TOOL_IDENTITY.json"), ("freeze", Path(manifest["source_freeze_path"])), ("PG_result", Path(base["PG_result_path"])), ("PG_inputs", Path(base["PG_inputs_path"]))):
        metadata[name] = digest(xp(path).read_bytes())
    return {"base2110": base_rows, "snapshot2112": snapshot_rows, "tools": tool_rows, "R5_delivery4": overlays, "metadata": metadata}

def expected(rows: dict[str, object], manifest: dict[str, object], base: dict[str, object], tools: dict[str, object]) -> bool:
    return (rows["base2110"] == base["files"]
        and rows["snapshot2112"] == manifest["files"]
        and rows["tools"] == tools["files"]
        and rows["R5_delivery4"] == {name: row["frozen"] for name, row in manifest["overlays"].items()}
        and rows["metadata"] == {"manifest": MANIFEST_SHA, "base_manifest": BASE_SHA, "tool_manifest": TOOL_SHA, "freeze": FREEZE_SHA, "PG_result": base["PG_result_sha256"], "PG_inputs": base["PG_inputs_sha256"]})

def main() -> int:
    if sys.argv[1:] != ["--root-execute"]:
        print("BLOCKED_METADATA_ONLY: Root must review and execute --root-execute; no Mypy launched.", flush=True)
        return 2
    started = time.time()
    manifest = read_pinned("INPUT_MANIFEST_2112.json", MANIFEST_SHA)
    base = read_pinned("BASE_CURRENT_2110_INPUTS.json", BASE_SHA)
    tools = read_pinned("TOOL_IDENTITY.json", TOOL_SHA)
    assert manifest["counts"] == {"all_static": 2112, "python": 2101, "py_typed": 8, "deploy_python": 15, "locks": 2, "pyproject": 1}
    assert len(base["files"]) == 2110 and len(manifest["files"]) == 2112
    assert len(base["markers"]) == 8 and len(base["deploy_python"]) == 15
    targets = ["src/trader/sys/service/paper_inputs.py", "src/trader/sys/service/paper_service.py", "tests/unit/service/test_native_paper_inputs.py", "tests/unit/service/test_native_paper_service.py"]
    assert manifest["targets"] == targets and manifest["configured_mypy"]["strict"] is True
    snapshot = Path(manifest["snapshot"])
    before = capture(manifest, base, tools)
    before_sha = save("MYPY4_INPUTS_BEFORE.json", before)
    assert expected(before, manifest, base, tools), "input preparation identity refused before Mypy"
    cache = D / "private-mypy-cache"
    assert not cache.exists(), "one fresh actual run only"
    # Exact original config: strict=True/Linux/3.13 remain unchanged; no platform/version/import overrides.
    argv = [tools["python_executable"], "-I", "-B", "-X", "utf8", "-m", "mypy", "--config-file", str(snapshot / "pyproject.toml"), "--no-incremental", "--cache-dir", str(cache), *(str(snapshot / logical) for logical in targets)]
    start = {"status": "RUNNING_CURRENT_PGF_R5_STRICT_MYPY4_ONLY", "argv": argv, "cwd": str(snapshot), "runner_sha256": digest(Path(__file__).read_bytes()), "manifest_sha256": MANIFEST_SHA, "before_sha256": before_sha, "started_unix": started, "old1185_static_tool0_reused_AH_RED": True, "runtime_acceptance": False}
    start_sha = save("MYPY4_START.json", start)
    stdout_path, stderr_path = D / "MYPY4.stdout.txt", D / "MYPY4.stderr.txt"
    with stdout_path.open("xb") as out, stderr_path.open("xb") as err:
        process = subprocess.Popen(argv, cwd=snapshot, stdout=out, stderr=err)
        save("MYPY4_PROCESS.json", {"pid": process.pid, "start_sha256": start_sha, "argv": argv})
        code = process.wait()
    after = capture(manifest, base, tools)
    after_sha = save("MYPY4_INPUTS_AFTER.json", after)
    identity = before == after and expected(after, manifest, base, tools)
    result = {"status": "PASS" if code == 0 and identity else "RED" if identity else "UNQUALIFIED_IDENTITY_FAILURE", "process_exit": code, "all_input_identity": identity, "before_sha256": before_sha, "after_sha256": after_sha, "target_count": 4, "static_input_count": 2112, "deploy_python_count": 15, "marker_count": 8, "pyproject_sha256": manifest["pyproject_sha256"], "tool_manifest_sha256": TOOL_SHA, "source_freeze_sha256": FREEZE_SHA, "runner_sha256": start["runner_sha256"], "stdout_sha256": digest(stdout_path.read_bytes()), "stderr_sha256": digest(stderr_path.read_bytes()), "stdout_bytes": stdout_path.stat().st_size, "stderr_bytes": stderr_path.stat().st_size, "elapsed_seconds": round(time.time()-started, 3), "full_stdout_retained": str(stdout_path), "full_stderr_retained": str(stderr_path), "runtime_acceptance": False, "independent_source_review": "OPEN", "whole_phase_acceptance": False, "base1185_static_tool0_reused_AH_scope_stays_RED": True}
    result_sha = save("MYPY4_RESULT.json", result)
    print(json.dumps({"status": result["status"], "process_exit": code, "result_sha256": result_sha, "stdout": str(stdout_path), "stderr": str(stderr_path)}), flush=True)
    return 0 if code == 0 and identity else 1

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        failure = {"status": "UNQUALIFIED_PREPARATION_OR_IDENTITY_FAILURE", "exception": type(exc).__name__, "traceback": traceback.format_exc(), "runner_sha256": digest(Path(__file__).read_bytes()), "runtime_acceptance": False}
        try:
            save("MYPY4_FAILURE.json", failure)
        except FileExistsError:
            pass
        raise
