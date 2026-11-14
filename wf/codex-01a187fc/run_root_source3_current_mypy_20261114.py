"""First strict type check of the actual Root source3, with complete static input identity."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess
import time

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
D = R / ".cache/p5-root-source3-current-type"
D.mkdir(exist_ok=False)
PROTECTED = "deploy/router/bootstrap.toml"
digest = lambda b: hashlib.sha256(b).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
manifest_path = R / ".cache/p5-factory-r5-type4/r8-failed2-v1/R8_EFFECTIVE_INPUT_MANIFEST_2112.json"
manifest_raw = manifest_path.read_bytes()
assert digest(manifest_raw) == "1c072632d6c81cdeec3eace0ed429ad990d948aeadfbac84692f6486a8958ef4"
manifest = json.loads(manifest_raw)
tools_raw = Path(manifest["tool_manifest_path"]).read_bytes()
assert digest(tools_raw) == manifest["tool_manifest_sha256"] == "4a7ee55e6ae9d90c17bd4f6cee63a0b2b0a97b57ebad80abed09ec20e7e6ff00"
tools = json.loads(tools_raw)
targets = ["src/trader/adapters/binance/market_endpoints.py", "src/trader_domain/market_models.py", "tests/architecture/test_venue_static.py"]
expected_target = dict(zip(targets, ["8b9accd9e4dcb796df9ff035babd739cdc3b6da4ad772d32b145848e2419b5c1", "e3a8d4cfc617fa4f48db3c6a314665c2e6d285a2fa87c0c46303cf5a5ad11d47", "16f32a4b99226ea30b73f870b328a0523e8e6e0b75c8c44153270885ae602b14"]))
def capture():
    git_meta = subprocess.check_output(["git", "-c", "core.fsmonitor=false", "ls-files", "-s", "-z"], cwd=W, env=env)
    entries = [record.split(b"\t", 1)[1].decode("utf-8") for record in git_meta.split(b"\0") if record]
    assert len(entries) == 2593 and len(set(entries)) == 2593
    # Refuse the protected NAME before physical path construction, read/stat/hash.
    public = [name for name in entries if name != PROTECTED]
    names = sorted(name for name in public if name.endswith(".py") or name.endswith("/py.typed") or name in ("pyproject.toml", "requirements.lock", "requirements-dev.lock"))
    assert set(names) == set(manifest["physical_files"]) and len(names) == 2112
    assert sum(name.endswith("/py.typed") for name in names) == 8
    assert sum(name.startswith("deploy/") and name.endswith(".py") for name in names) == 15
    files = {}
    for name in names:
        assert name != PROTECTED and all(p not in ("", ".", "..") for p in name.split("/"))
        raw = (W / name).read_bytes()
        files[name] = {"sha256": digest(raw), "bytes": len(raw)}
    for name, expected in expected_target.items():
        assert files[name]["sha256"] == expected, name
    assert files["pyproject.toml"]["sha256"] == "ce02eb06e15eae0fc13ccdeddf2e5b074dcd758a3b50f54a63b60c698d5673fe"
    tool_rows = {}
    for path, expected in tools["files"].items():
        raw = Path(path).read_bytes()
        row = {"sha256": digest(raw), "bytes": len(raw)}
        assert row == expected, path
        tool_rows[path] = row
    return {"static2112": files, "tools": tool_rows, "git_metadata_sha256": digest(git_meta), "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W, text=True).strip(), "manifest_sha256": digest(manifest_path.read_bytes()), "tool_manifest_sha256": digest(Path(manifest["tool_manifest_path"]).read_bytes()), "runner_sha256": digest(Path(__file__).read_bytes())}
def save(name, value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    with (D / name).open("xb") as f:
        f.write(raw)
    return digest(raw)
start = time.time()
before = capture()
before_sha = save("INPUTS_BEFORE.json", before)
argv = [tools["python_executable"], "-I", "-B", "-X", "utf8", "-m", "mypy", "--config-file", "pyproject.toml", "--no-incremental", "--cache-dir", str(D / "private-cache"), *targets]
save("START.json", {"at": datetime.now(timezone.utc).isoformat(), "status": "RUNNING_FIRST_ACTUAL_ROOT_SOURCE3_STRICT_TYPES", "argv": argv, "cwd": str(W), "before_sha256": before_sha, "head": before["head"], "runtime": False, "phase5": "OPEN"})
with (D / "MYPY3.stdout.txt").open("xb") as out, (D / "MYPY3.stderr.txt").open("xb") as err:
    q = subprocess.Popen(argv, cwd=W, env=env, stdout=out, stderr=err)
    save("PROCESS.json", {"pid": q.pid, "argv": argv})
    code = q.wait()
after = capture()
after_sha = save("INPUTS_AFTER.json", after)
identity = before == after
result = {"status": "PASS" if code == 0 and identity else "RED" if identity else "UNQUALIFIED_IDENTITY_FAILURE", "process_exit": code, "all_static2112_tools_metadata_identity": identity, "before_sha256": before_sha, "after_sha256": after_sha, "targets": targets, "source_head": before["head"], "source3": expected_target, "stdout_sha256": digest((D / "MYPY3.stdout.txt").read_bytes()), "stderr_sha256": digest((D / "MYPY3.stderr.txt").read_bytes()), "elapsed_seconds": round(time.time()-start, 3), "runtime": False, "factory_R8_prior_type2_not_replayed": True, "mandatory_AH_runtime19": "BLOCKED_PENDING_CURRENT_REPAIRS_QUALIFICATION", "phase5": "OPEN"}
result_sha = save("RESULT.json", result)
print(json.dumps({"status": result["status"], "process_exit": code, "result_sha256": result_sha, "stdout": str(D / "MYPY3.stdout.txt")}), flush=True)
raise SystemExit(0 if code == 0 and identity else 1)
