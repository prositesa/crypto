from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
import zlib

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
D = Path(__file__).parent
F = D / "SOURCE_FREEZE_R6_PRETYPE.json"
EXPECTED_FREEZE = "10a201742f80f75ac0dbd4640362918e6c59d6d6db7195d20e4ab39651a35cee"
EXPECTED_HEAD = "7d75f1b8bf0fc5b65d6c6be0b81bda71eb8e9801"
EXPECTED_TREE = "fcb793063538998b585820987b35210810df3570"
PREFIX = "MYPY7_R16_R6"

def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def save(name: str, value: object) -> str:
    data = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    with (D / name).open("xb") as handle:
        handle.write(data)
    return digest(data)

def git_identity() -> dict[str, str]:
    gitfile = (W / ".git").read_text(encoding="utf-8").strip()
    assert gitfile.startswith("gitdir: "), "actual worktree gitdir required"
    gitdir = Path(gitfile[8:])
    common = (gitdir / (gitdir / "commondir").read_text(encoding="utf-8").strip()).resolve()
    head = (gitdir / "HEAD").read_text(encoding="utf-8").strip()
    if head.startswith("ref: "):
        ref = head[5:]
        loose = common / ref
        if loose.exists():
            head = loose.read_text(encoding="utf-8").strip()
        else:
            matches = [line.split(" ")[0] for line in (common / "packed-refs").read_text(encoding="utf-8").splitlines() if line.endswith(" " + ref)]
            assert len(matches) == 1, "actual HEAD ref must resolve uniquely"
            head = matches[0]
    raw = zlib.decompress((common / "objects" / head[:2] / head[2:]).read_bytes())
    header, commit = raw.split(b"\0", 1)
    assert header.startswith(b"commit "), "actual loose commit object required"
    tree_rows = [line[5:].decode("ascii") for line in commit.splitlines() if line.startswith(b"tree ")]
    assert len(tree_rows) == 1
    return {"head": head, "tree": tree_rows[0]}

def context() -> dict[str, object]:
    rows: dict[str, dict[str, object]] = {}
    for root in ("src", "tests", "scripts", "tools"):
        for path in sorted((W / root).rglob("*.py")):
            logical = path.relative_to(W).as_posix()
            assert logical != "deploy/router/bootstrap.toml"
            data = path.read_bytes()
            rows[logical] = {"sha256": digest(data), "bytes": len(data)}
    source_count = len(rows)
    for logical in ("src/trader/py.typed", "src/trader_ctl/py.typed", "src/trader_dash/py.typed", "src/trader_domain/py.typed", "src/trader_harness/py.typed", "src/trader_lab/py.typed", "src/trader_safebox/py.typed", "src/trader_shim/py.typed", "pyproject.toml", "requirements.lock", "requirements-dev.lock"):
        data = (W / logical).read_bytes()
        rows[logical] = {"sha256": digest(data), "bytes": len(data)}
    assert source_count == 2084, ("current Python source context", source_count)
    assert len(rows) == 2095, ("current complete defined context", len(rows))
    return {"definition": "all .py under src/tests/scripts/tools plus 8 py.typed markers, pyproject.toml and 2 lockfiles; deploy15 intentionally outside this defined2095 context", "python_files": source_count, "count": len(rows), "files": rows, "git": git_identity()}

def inputs(freeze: dict[str, object]) -> dict[str, object]:
    result: dict[str, object] = {}
    assert digest(F.read_bytes()) == EXPECTED_FREEZE
    for row in freeze["files"]:
        logical = row["logical"]
        delivery = Path(row["immutable_path"])
        candidate = D / "candidate" / logical
        original = W / logical
        values = {}
        for name, path in (("delivery", delivery), ("candidate", candidate), ("actual", original)):
            data = path.read_bytes()
            values[name] = {"path": str(path), "sha256": digest(data), "bytes": len(data)}
        assert values["delivery"]["sha256"] == row["sha256"], (logical, "immutable pin")
        assert values["candidate"]["sha256"] == row["sha256"], (logical, "candidate pin")
        assert values["delivery"]["bytes"] == row["bytes"]
        assert values["actual"]["sha256"] == row["original_sha256"], (logical, "original physical source")
        result[logical] = values
    return result

def main() -> int:
    started = time.time()
    freeze = json.loads(F.read_text(encoding="utf-8"))
    assert len(freeze["files"]) == 5
    before = context()
    assert before["git"] == {"head": EXPECTED_HEAD, "tree": EXPECTED_TREE}, before["git"]
    before_inputs = inputs(freeze)
    before_sha = save(PREFIX + "_CONTEXT_BEFORE.json", before)
    before_input_sha = save(PREFIX + "_INPUTS_BEFORE.json", before_inputs)
    argv = [sys.executable, "-I", "-B", "-m", "mypy", "--config-file", str(W / "pyproject.toml"), "--no-incremental", "--cache-dir", str(D / "private-mypy7-r16-r6-cache")]
    for row in freeze["files"]:
        argv.extend(("--shadow-file", str(W / row["logical"]), row["immutable_path"]))
    argv.extend(str(W / row["logical"]) for row in freeze["files"] if row["logical"] not in {"src/trader/risk/native_paper.py", "tests/unit/risk/test_native_paper_entry_kernel.py"})
    start = {"status": "STARTING_R16_R6_FAILED3_ALL5_OVERLAYS", "old_ba706_mypy": "NEVER_STARTED", "freeze_sha256": EXPECTED_FREEZE, "runner_sha256": digest(Path(__file__).read_bytes()), "argv": argv, "cwd": str(W), "python": sys.version, "before_context_sha256": before_sha, "before_inputs_sha256": before_input_sha, "git": before["git"], "started_unix": started}
    start_sha = save(PREFIX + "_START.json", start)
    print(json.dumps({"status": "STARTING", "start_sha256": start_sha, "runner_sha256": start["runner_sha256"], "context_count": before["count"], "head": EXPECTED_HEAD, "tree": EXPECTED_TREE}), flush=True)
    stdout_path = D / (PREFIX + "_stdout.txt")
    stderr_path = D / (PREFIX + "_stderr.txt")
    with stdout_path.open("xb") as out, stderr_path.open("xb") as err:
        process = subprocess.Popen(argv, cwd=W, stdout=out, stderr=err)
        print(json.dumps({"status": "RUNNING", "pid": process.pid}), flush=True)
        code = process.wait()
    after = context()
    after_inputs = inputs(freeze)
    after_sha = save(PREFIX + "_CONTEXT_AFTER.json", after)
    after_input_sha = save(PREFIX + "_INPUTS_AFTER.json", after_inputs)
    identity = before == after and before_inputs == after_inputs
    result = {"status": "PASS" if code == 0 and identity else "RED" if identity else "UNQUALIFIED_IDENTITY_FAILURE", "exit_code": code, "identity": identity, "python_files": before["python_files"], "context_count": before["count"], "changed_context": [name for name in sorted(set(before["files"]) | set(after["files"])) if before["files"].get(name) != after["files"].get(name)], "git_before": before["git"], "git_after": after["git"], "freeze_sha256": EXPECTED_FREEZE, "runner_sha256": start["runner_sha256"], "context_before_sha256": before_sha, "context_after_sha256": after_sha, "inputs_before_sha256": before_input_sha, "inputs_after_sha256": after_input_sha, "stdout_sha256": digest(stdout_path.read_bytes()), "stderr_sha256": digest(stderr_path.read_bytes()), "duration_seconds": round(time.time() - started, 3), "runtime": "UNRUN_PENDING_LINUX", "target_count": 3, "overlay_count": 5, "Native_prior_clean_evidence": "edb18311709206b4b93b432af5bb2b4e2b11a34c0a4405d59d57d2b323d6d912 exact2bb0 unchanged target, not rerun", "kernel_prior_clean_evidence": "50a8b7c8bfc99c2fec159bf4e2f6d7d99559c595987978f4fd045b6beeac56e0; exact3098 target unchanged, not rerun", "source_review": "finite_R6_kind_leaf_Root_review_pending"}
    result_sha = save(PREFIX + "_RESULT.json", result)
    print(json.dumps({**result, "result_sha256": result_sha}), flush=True)
    print(stdout_path.read_text(encoding="utf-8", errors="replace"), end="", flush=True)
    print(stderr_path.read_text(encoding="utf-8", errors="replace"), end="", flush=True)
    return 0 if code == 0 and identity else 1

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        failure = {"status": "PREPARATION_OR_IDENTITY_REFUSAL_NO_ACCEPTANCE", "type": type(exc).__name__, "traceback": traceback.format_exc(), "runner_sha256": digest(Path(__file__).read_bytes())}
        try:
            pin = save(PREFIX + "_FAILURE.json", failure)
        except FileExistsError:
            pin = "failure-output-already-exists"
        print(json.dumps({"status": failure["status"], "failure_sha256": pin, "type": failure["type"]}), flush=True)
        raise
