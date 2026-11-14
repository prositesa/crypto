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
F = D / "SOURCE_FREEZE_R7_PRETYPE.json"
EXPECTED_FREEZE = "4db36eb243ad6da8b63afd40e5d4a04988fdd4365f05e35beb67444c9b65e824"
EXPECTED_HEAD = "c9a308175a05a5df1bd3b84ee1a3e7c4911fa537"
EXPECTED_TREE = "a32a45b214847bfd7072f5fae5e3f19a810f0612"
PREFIX = "MYPY8_R16_R7"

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

def public_status() -> dict[str, object]:
    command = ["git", "-C", str(W), "status", "--porcelain=v1", "--untracked-files=no", "--", ".", ":(exclude)deploy/router/bootstrap.toml"]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    assert result.stdout == b"", "public tracked worktree must be clean; protected name excluded"
    assert result.stderr == b"", "public status stderr must be empty"
    return {"command": command, "exit_code": result.returncode, "stdout_sha256": digest(result.stdout), "stderr_sha256": digest(result.stderr), "protected": "NAME_PATHSPEC_EXCLUSION_ONLY_NO_PROTECTED_PATH_OBJECT_CONTENT_STAT_HASH"}


def context() -> dict[str, object]:
    packet_path = D / "APPROVED_2110_NAMES_REUSE_R7.json"
    packet_bytes = packet_path.read_bytes()
    assert digest(packet_bytes) == "72b2f7efc620eb96233d671365d505c2feecb7b2cb03ad412b1b410fa85b8a27"
    packet = json.loads(packet_bytes.decode("utf-8"))
    original_packet = Path(packet["source_packet"])
    assert digest(original_packet.read_bytes()) == packet["source_packet_sha256"] == "b7a9d9ddef21c93e823ebf1dc766c1acf5fa453dc8570bc76e23b998c1e9ccd2"
    names = packet["paths"]
    assert len(names) == len(set(names)) == 2110 and names == sorted(names)
    assert "deploy/router/bootstrap.toml" not in names
    assert sum(name.endswith(".py") for name in names) == 2099
    assert sum(name.startswith("deploy/router/") and name.endswith(".py") for name in names) == 15
    assert sum(name.endswith("/py.typed") for name in names) == 8
    rows: dict[str, dict[str, object]] = {}
    for logical in names:
        assert not logical.startswith("/") and "\\" not in logical
        assert all(part not in ("", ".", "..") for part in logical.split("/"))
        assert logical.endswith((".py", "/py.typed")) or logical in {"pyproject.toml", "requirements.lock", "requirements-dev.lock"}
        data = (W / logical).read_bytes()
        rows[logical] = {"sha256": digest(data), "bytes": len(data)}
    return {"definition": "bounded static: existing approved tracked names2110 =2099 public Python including15 deploy/router +8 py.typed +pyproject+2locks; no new2591 inventory claim", "python_files": 2099, "deploy_python_files": 15, "count": len(rows), "files": rows, "git": git_identity(), "public_status": public_status(), "names_packet_sha256": digest(packet_bytes), "approved_original_packet_sha256": packet["source_packet_sha256"], "protected": "NAME_METADATA_ONLY_NEVER_IN_CONTENT_INVENTORY", "prior_inventory_provenance": "Root-approved START before.inputs keys; known names unchanged6bd->43d->c9a; not a replacement index reader"}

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
    argv = [sys.executable, "-I", "-B", "-m", "mypy", "--config-file", str(W / "pyproject.toml"), "--no-incremental", "--cache-dir", str(D / "private-mypy8-r16-r7-cache")]
    for row in freeze["files"]:
        argv.extend(("--shadow-file", str(W / row["logical"]), row["immutable_path"]))
    argv.extend(str(W / row["logical"]) for row in freeze["files"] if row["logical"] != "tests/unit/risk/test_native_paper_entry_kernel.py")
    start = {"status": "STARTING_R16_R7_CHANGED4_ALL5_OVERLAYS_DEFINED_PUBLIC2110", "old_ba706_mypy": "NEVER_STARTED", "freeze_sha256": EXPECTED_FREEZE, "runner_sha256": digest(Path(__file__).read_bytes()), "argv": argv, "cwd": str(W), "python": sys.version, "before_context_sha256": before_sha, "before_inputs_sha256": before_input_sha, "git": before["git"], "started_unix": started}
    assert not (D / "private-mypy8-r16-r7-cache").exists(), "fresh private cache required"
    start_sha = save(PREFIX + "_START.json", start)
    print(json.dumps({"status": "STARTING", "start_sha256": start_sha, "runner_sha256": start["runner_sha256"], "context_count": before["count"], "head": EXPECTED_HEAD, "tree": EXPECTED_TREE}), flush=True)
    stdout_path = D / (PREFIX + "_stdout.txt")
    stderr_path = D / (PREFIX + "_stderr.txt")
    with stdout_path.open("xb") as out, stderr_path.open("xb") as err:
        process = subprocess.Popen(argv, cwd=W, stdout=out, stderr=err)
        process_pin = save(PREFIX + "_PROCESS.json", {"pid": process.pid, "started_unix": time.time(), "runner_sha256": start["runner_sha256"], "start_sha256": start_sha, "argv": argv})
        print(json.dumps({"status": "RUNNING", "pid": process.pid, "process_sha256": process_pin}), flush=True)
        code = process.wait()
    after = context()
    after_inputs = inputs(freeze)
    after_sha = save(PREFIX + "_CONTEXT_AFTER.json", after)
    after_input_sha = save(PREFIX + "_INPUTS_AFTER.json", after_inputs)
    identity = before == after and before_inputs == after_inputs
    result = {"status": "PASS" if code == 0 and identity else "RED" if identity else "UNQUALIFIED_IDENTITY_FAILURE", "exit_code": code, "identity": identity, "python_files": before["python_files"], "context_count": before["count"], "changed_context": [name for name in sorted(set(before["files"]) | set(after["files"])) if before["files"].get(name) != after["files"].get(name)], "git_before": before["git"], "git_after": after["git"], "freeze_sha256": EXPECTED_FREEZE, "runner_sha256": start["runner_sha256"], "context_before_sha256": before_sha, "context_after_sha256": after_sha, "inputs_before_sha256": before_input_sha, "inputs_after_sha256": after_input_sha, "stdout_sha256": digest(stdout_path.read_bytes()), "stderr_sha256": digest(stderr_path.read_bytes()), "duration_seconds": round(time.time() - started, 3), "runtime": "UNRUN_PENDING_LINUX", "target_count": 4, "overlay_count": 5, "Native_scope": "R7 d877 changed; actually targeted, old2bb clean evidence not current", "kernel_prior_clean_evidence": "50a8b7c8bfc99c2fec159bf4e2f6d7d99559c595987978f4fd045b6beeac56e0; exact3098 target unchanged, not rerun", "source_review": "full integrated source debt retained; Root finite same-subject R7 review pending; no runtime/phase acceptance", "private_context": "actual W all approved2110 RAW before/after; ALL5 shadow-file overlays; fresh isolated cache, no stubs or copied product context", "not_claimed": "no new full2591 metadata inventory and no whole5 typing GREEN"}
    result_sha = save(PREFIX + "_RESULT.json", result)
    print(json.dumps({**result, "result_sha256": result_sha}), flush=True)
    output_lines = stdout_path.read_text(encoding="utf-8", errors="replace").splitlines()
    print("\n".join(output_lines[:80]), flush=True)
    print(json.dumps({"stdout_total_lines": len(output_lines), "full_stdout_retained": str(stdout_path)}), flush=True)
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
