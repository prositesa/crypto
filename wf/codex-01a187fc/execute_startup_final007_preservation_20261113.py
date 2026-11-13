"""Invoke the pinned original preservation tool once and retain its actual result."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "root-final007-preservation-preflight-v1"
T = R / "_wf/codex-01a187fc/preserve_startup_author_checkpoint_20261113.py"
P = R / "_wf/codex-01a187fc/startup_final_core007_event_20261113.json"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha(T.read_bytes()) == "1aa8610b60a21ddac0e27a5639361faf1d65bbba137988f508d5e2461b995ed1"
assert sha(P.read_bytes()) == "e5cf72b5c62b9f2532a89b2deb5a613fd7a55efef8036998b8eba79bfff46705"
assert sha((E / "PREPARATION.json").read_bytes()) == "e8f6c45e6be717ce854aee6adceb0a2d96ec46d3def19e993d8706d8d68f6add"
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")


def put(path: Path, value: object) -> None:
    with path.open("xb") as output:
        output.write((json.dumps(value, indent=2) + "\n").encode("utf-8"))


command = [sys.executable, "-I", "-B", "-X", "utf8", str(T), str(P)]
with (E / "PRESERVE.stdout.log").open("xb") as out, (E / "PRESERVE.stderr.log").open("xb") as err:
    child = subprocess.Popen(command, cwd=R, env=ENV, stdout=out, stderr=err)
    put(E / "PRESERVE.START.json", {"utc": datetime.now(UTC).isoformat(), "workflow_pid": os.getpid(),
                                 "child_pid": child.pid, "command": command, "tool_sha256": sha(T.read_bytes()),
                                 "event_sha256": sha(P.read_bytes())})
    print("STARTUP_SOURCE_PRESERVATION_RUNNING", child.pid, flush=True)
    code = child.wait()
result = {"exit": code, "stdout_sha256": sha((E / "PRESERVE.stdout.log").read_bytes()),
          "stderr_sha256": sha((E / "PRESERVE.stderr.log").read_bytes()),
          "tool_after_sha256": sha(T.read_bytes()), "event_after_sha256": sha(P.read_bytes())}
put(E / "PRESERVE.PROCESS_RESULT.json", result)
if code:
    print((E / "PRESERVE.stdout.log").read_text(encoding="utf-8")[-1800:])
    print((E / "PRESERVE.stderr.log").read_text(encoding="utf-8")[-1800:])
    raise SystemExit(code)
assert result["tool_after_sha256"] == "1aa8610b60a21ddac0e27a5639361faf1d65bbba137988f508d5e2461b995ed1"
assert result["event_after_sha256"] == "e5cf72b5c62b9f2532a89b2deb5a613fd7a55efef8036998b8eba79bfff46705"
source_commit_path = B / "root-final007-source-preservation-v1/SOURCE_COMMIT.json"
source_commit = json.loads(source_commit_path.read_bytes())
assert source_commit["git_metadata_count"] == 2513 and source_commit["remote_verified"] is True
source29 = json.loads((E / "SOURCE29.json").read_bytes())
assert len(source29) == 29
for name, row in source29.items():
    raw = (W / name).read_bytes()
    assert sha(raw) == row["sha256"] and len(raw) == row["bytes"], name
    committed = subprocess.check_output(["git", "-c", "core.fsmonitor=false", "show", source_commit["head"] + ":" + name], cwd=W, env=ENV)
    assert committed == raw, name
assert not subprocess.check_output(["git", "-c", "core.fsmonitor=false", "status", "--porcelain"], cwd=W, env=ENV)
put(E / "VERIFIED_SOURCE_COMMIT.json", {"head": source_commit["head"], "tree": source_commit["tree"],
                                      "git_metadata_count": 2513, "all29_working_and_committed_exact": True,
                                      "source_commit_sha256": sha(source_commit_path.read_bytes()), "remote_verified": True,
                                      "scope": "WIP_SOURCE_ONLY_NO_ACCEPTANCE"})
print(json.dumps({"head": source_commit["head"], "tree": source_commit["tree"], "git_metadata_count": 2513,
                  "all29_working_and_committed_exact": True, "source_commit_sha256": sha(source_commit_path.read_bytes()),
                  "verified_sha256": sha((E / "VERIFIED_SOURCE_COMMIT.json").read_bytes())}), flush=True)
