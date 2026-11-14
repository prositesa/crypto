from __future__ import annotations
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import traceback

D = Path("C:/Users/NSDAA/CRYPTO/.cache/p5-factory-r5-type4/r8-failed2-v1")
MANIFEST_SHA = "1c072632d6c81cdeec3eace0ed429ad990d948aeadfbac84692f6486a8958ef4"
PROTECTED = "deploy/router/bootstrap.toml"

def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def xp(path: Path) -> Path:
    return Path("\\\\?\\" + str(path))

def save(name: str, value: object) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    with xp(D / name).open("xb") as handle:
        handle.write(raw)
    return digest(raw)

def pinned(path: Path, expected: str) -> object:
    raw = xp(path).read_bytes()
    assert digest(raw) == expected, (str(path), "metadata identity")
    return json.loads(raw.decode("utf-8"))

def public_rows(root: Path, files: dict[str, object]) -> dict[str, object]:
    assert PROTECTED not in files
    rows = {}
    for name in sorted(files):
        assert name != PROTECTED and not name.startswith("/") and "\\" not in name
        assert all(part not in ("", ".", "..") for part in name.split("/"))
        raw = xp(root / name).read_bytes()
        rows[name] = {"sha256": digest(raw), "bytes": len(raw)}
    return rows

def capture(manifest: dict[str, object], base: dict[str, object], tools: dict[str, object]) -> dict[str, object]:
    physical = public_rows(Path(manifest["snapshot"]), manifest["physical_files"])
    base_rows = public_rows(Path(base["source"]), base["files"])
    effective = dict(physical)
    shadows = {}
    original_deliveries = {}
    for name, row in sorted(manifest["shadows"].items()):
        assert name != PROTECTED
        raw = xp(Path(row["delivery_path"])).read_bytes()
        shadows[name] = {"sha256": digest(raw), "bytes": len(raw)}
        effective[name] = shadows[name]
        original = xp(Path(row["original_delivery_path"])).read_bytes()
        original_deliveries[name] = {"sha256": digest(original), "bytes": len(original)}
    tool_rows = {}
    for path in sorted(tools["files"]):
        raw = Path(path).read_bytes()
        tool_rows[path] = {"sha256": digest(raw), "bytes": len(raw)}
    metadata = {}
    for label, path in (("manifest", D / "R8_EFFECTIVE_INPUT_MANIFEST_2112.json"), ("base_manifest", Path(manifest["base_manifest_path"])), ("tool_manifest", Path(manifest["tool_manifest_path"])), ("R5_manifest", Path(manifest["R5_manifest_path"])), ("R5_result", Path(manifest["R5_actual_RED_result_path"])), ("R5_after", Path(manifest["R5_actual_after_path"])), ("R8_freeze", Path(manifest["R8_freeze_path"])), ("prior_type_failure", Path(manifest["prior_type_failure_path"])), ("prior_read_failure", Path(manifest["prior_read_failure_path"])), ("PG_result", Path(base["PG_result_path"])), ("PG_inputs", Path(base["PG_inputs_path"]))):
        metadata[label] = digest(xp(path).read_bytes())
    return {"physical_R5_2112": physical, "effective_R8_2112": effective, "base_PGF2110": base_rows, "shadow3": shadows, "original_long_delivery3": original_deliveries, "tools": tool_rows, "metadata": metadata, "runner_sha256": digest(Path(__file__).read_bytes())}

def expected(rows: dict[str, object], manifest: dict[str, object], base: dict[str, object], tools: dict[str, object]) -> bool:
    return (rows["physical_R5_2112"] == manifest["physical_files"]
        and rows["effective_R8_2112"] == manifest["effective_files"]
        and rows["base_PGF2110"] == base["files"]
        and rows["shadow3"] == {name: row["R8"] for name, row in manifest["shadows"].items()}
        and rows["original_long_delivery3"] == {name: row["R8"] for name, row in manifest["shadows"].items()}
        and rows["tools"] == tools["files"]
        and rows["metadata"] == {"manifest": MANIFEST_SHA, "base_manifest": manifest["base_manifest_sha256"], "tool_manifest": manifest["tool_manifest_sha256"], "R5_manifest": manifest["R5_manifest_sha256"], "R5_result": manifest["R5_actual_RED_result_sha256"], "R5_after": manifest["R5_actual_after_sha256"], "R8_freeze": manifest["R8_freeze_sha256"], "prior_type_failure": manifest["prior_type_failure_sha256"], "prior_read_failure": manifest["prior_read_failure_sha256"], "PG_result": base["PG_result_sha256"], "PG_inputs": base["PG_inputs_sha256"]})

def main() -> int:
    if sys.argv[1:] != ["--root-execute"]:
        print("BLOCKED_METADATA_ONLY: Root must review and execute --root-execute; no Mypy launched.", flush=True)
        return 2
    started = time.time()
    manifest = pinned(D / "R8_EFFECTIVE_INPUT_MANIFEST_2112.json", MANIFEST_SHA)
    base = pinned(Path(manifest["base_manifest_path"]), manifest["base_manifest_sha256"])
    tools = pinned(Path(manifest["tool_manifest_path"]), manifest["tool_manifest_sha256"])
    targets = ["src/trader/sys/service/paper_inputs.py", "src/trader/sys/service/paper_service.py", ]
    assert manifest["targets"] == targets and len(manifest["shadows"]) == 3
    assert all(len(row["delivery_path"]) < 200 for row in manifest["shadows"].values())
    assert manifest["counts"] == {"all_static": 2112, "python": 2101, "py_typed": 8, "deploy_python": 15, "locks": 2, "pyproject": 1}
    assert len(base["markers"]) == 8 and len(base["deploy_python"]) == 15
    before = capture(manifest, base, tools)
    before_sha = save("MYPY2_INPUTS_BEFORE.json", before)
    assert expected(before, manifest, base, tools), "R8 failed2 input identity refused before launch"
    cache = D / "private-mypy-cache"
    assert not cache.exists(), "one fresh actual run only"
    snapshot = Path(manifest["snapshot"])
    argv = [tools["python_executable"], "-I", "-B", "-X", "utf8", "-m", "mypy", "--config-file", str(snapshot / "pyproject.toml"), "--no-incremental", "--cache-dir", str(cache)]
    for name in sorted(manifest["shadows"]):
        row = manifest["shadows"][name]
        argv.extend(("--shadow-file", row["physical_R5_path"], row["delivery_path"]))
    argv.extend(str(snapshot / name) for name in targets)
    start = {"status": "RUNNING_R8_SAME_OBJECT_FAILED2_WITH_CLEAN_CONTEXT_STRICT_MYPY_ONLY", "argv": argv, "cwd": str(snapshot), "runner_sha256": before["runner_sha256"], "before_sha256": before_sha, "manifest_sha256": MANIFEST_SHA, "started_unix": started, "original_config_strict": True, "serviceTest23bc_not_retargeted": True, "runtime_acceptance": False}
    start_sha = save("MYPY2_START.json", start)
    stdout_path, stderr_path = D / "MYPY2.stdout.txt", D / "MYPY2.stderr.txt"
    with stdout_path.open("xb") as out, stderr_path.open("xb") as err:
        process = subprocess.Popen(argv, cwd=snapshot, stdout=out, stderr=err)
        save("MYPY2_PROCESS.json", {"pid": process.pid, "start_sha256": start_sha, "argv": argv})
        code = process.wait()
    after = capture(manifest, base, tools)
    after_sha = save("MYPY2_INPUTS_AFTER.json", after)
    identity = before == after and expected(after, manifest, base, tools)
    result = {"status": "PASS" if code == 0 and identity else "RED" if identity else "UNQUALIFIED_IDENTITY_FAILURE", "process_exit": code, "all_input_identity": identity, "before_sha256": before_sha, "after_sha256": after_sha, "target_count": 2, "shadow_count": 3, "effective_static_input_count": 2112, "physical_snapshot2112_unchanged": True, "deploy_python_count": 15, "marker_count": 8, "pyproject_sha256": manifest["pyproject_sha256"], "tool_manifest_sha256": manifest["tool_manifest_sha256"], "R8_freeze_sha256": manifest["R8_freeze_sha256"], "runner_sha256": start["runner_sha256"], "stdout_sha256": digest(stdout_path.read_bytes()), "stderr_sha256": digest(stderr_path.read_bytes()), "stdout_bytes": stdout_path.stat().st_size, "stderr_bytes": stderr_path.stat().st_size, "elapsed_seconds": round(time.time()-started, 3), "full_stdout_retained": str(stdout_path), "full_stderr_retained": str(stderr_path), "prior_R5_RED35_preserved": True, "prior_R6_RED25_preserved": True, "newTestad20_context_only_not_retargeted": True, "prior_exit2_long_shadow_read_failure_preserved": True, "prior_read_failure_sha256": manifest["prior_read_failure_sha256"], "original_long_and_short_shadow_identity": True, "serviceTest23bc_no_error_scope_reused": True, "runtime_acceptance": False, "independent_source_review": "OPEN", "phase5_closed": False}
    result_sha = save("MYPY2_RESULT.json", result)
    print(json.dumps({"status": result["status"], "process_exit": code, "result_sha256": result_sha, "stdout": str(stdout_path), "stderr": str(stderr_path)}), flush=True)
    return 0 if code == 0 and identity else 1

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        failure = {"status": "UNQUALIFIED_PREPARATION_OR_IDENTITY_FAILURE", "exception": type(exc).__name__, "traceback": traceback.format_exc(), "runner_sha256": digest(Path(__file__).read_bytes()), "runtime_acceptance": False}
        try:
            save("MYPY2_FAILURE.json", failure)
        except FileExistsError:
            pass
        raise
