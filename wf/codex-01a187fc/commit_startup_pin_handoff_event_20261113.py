"""Checked same-task HANDOFF/explicit-file commit; no product editing in this tool."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-homes-pin-repair-v1"
ALLOWED = {"deploy/router/brain_root_policy.py", "tests/unit/deploy/test_brain_clock_daemon_relay.py",
           "tests/unit/deploy/test_brain_status_cancel_native.py", "tests/unit/deploy/test_image_context.py",
           "AGENTS.md", "docs/spec/mistakes-ledger.md", "tests/unit/service/test_brain_current_status.py",
           "tests/safebox/attestd/test_current_status_native_execution.py", "src/trader_safebox/data/MANIFEST.toml"}
assert len(sys.argv) == 3
P = Path(sys.argv[1]).resolve()
assert P.is_relative_to(R / "_wf/codex-01a187fc")
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha(P.read_bytes()) == sys.argv[2]
event = json.loads(P.read_bytes())
E = B / event["evidence_leaf"]
assert E.parent == B and not E.exists()
E.mkdir()
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")


def put(path: Path, value: object) -> None:
    with path.open("xb") as output:
        output.write((json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


def git(name: str, *args: str) -> bytes:
    command = ["git", "-c", "core.fsmonitor=false", *args]
    with (E / (name + ".stdout.log")).open("xb") as out, (E / (name + ".stderr.log")).open("xb") as err:
        child = subprocess.Popen(command, cwd=W, env=ENV, stdout=out, stderr=err)
        put(E / (name + ".START.json"), {"command": command, "workflow_pid": os.getpid(), "child_pid": child.pid})
        code = child.wait()
    raw = (E / (name + ".stdout.log")).read_bytes()
    put(E / (name + ".RESULT.json"), {"exit": code, "stdout_sha256": sha(raw),
                                     "stderr_sha256": sha((E / (name + ".stderr.log")).read_bytes())})
    if code:
        raise SystemExit(code)
    return raw


assert git("head-before", "rev-parse", "HEAD").decode().strip() == event["expected_head"]
assert git("branch", "branch", "--show-current").decode().strip() == "codex/p6-current-status-startup"
assert not git("index-before", "diff", "--cached", "--name-only").strip()
stage = event["stage_files"]
assert len(stage) == len(set(stage)) and set(stage) <= ALLOWED
assert set(git("dirty-before", "diff", "--name-only").decode("utf-8").splitlines()) <= set(stage)
for name, expected in event["source_pins"].items():
    assert name != "deploy/router/bootstrap.toml" and sha((W / name).read_bytes()) == expected, name
hf = W / "docs/HANDOFF.md"
old = hf.read_bytes()
parts = old.decode("utf-8").split("\n\n")
current = [i for i, paragraph in enumerate(parts) if paragraph.startswith("ANSWER ") and "CURRENTSTARTUP" in paragraph]
assert len(current) == 1
parts[current[0]] = event["now"]
lines = "\n\n".join(parts).splitlines()
rows = [i for i, line in enumerate(lines) if line.startswith("| P6 genuine current-account STARTUP STATUS vertical |")]
summaries = [i for i, line in enumerate(lines) if line.startswith(event["summary_prefix"])]
assert len(rows) == len(summaries) == 1
lines[rows[0]], lines[summaries[0]] = event["row"], event["summary"]
(E / "HANDOFF.before.md").write_bytes(old)
assert hf.read_bytes() == old
temp = hf.with_name("HANDOFF.md.pin-repair-cas-tmp")
assert not temp.exists()
temp.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
assert hf.read_bytes() == old
os.replace(temp, hf)
git("stage", "add", "--", *stage, "docs/HANDOFF.md")
assert set(git("staged", "diff", "--cached", "--name-only").decode("utf-8").splitlines()) == set(stage) | {"docs/HANDOFF.md"}
git("commit", "commit", "-m", event["commit_message"])
head = git("head-after", "rev-parse", "HEAD").decode().strip()
tree = git("tree-after", "rev-parse", "HEAD^{tree}").decode().strip()
inventory = git("inventory-after", "ls-tree", "-r", "-z", "HEAD")
names = [row.split(b"\t", 1)[1].decode("utf-8") for row in inventory.split(b"\0") if row]
assert len(names) == 2513 and "deploy/router/bootstrap.toml" not in names
assert all(sha((W / name).read_bytes()) == expected for name, expected in event["source_pins"].items())
git("push", "push", "origin", "HEAD:refs/heads/codex/p6-current-status-startup")
assert git("remote", "ls-remote", "origin", "refs/heads/codex/p6-current-status-startup").decode().split()[0] == head
assert not git("status-after", "status", "--porcelain").strip()
put(E / "RESULT.json", {"head": head, "tree": tree, "parent": event["expected_head"], "git_metadata_count": 2513,
                        "event_sha256": sha(P.read_bytes()), "source_pins": event["source_pins"],
                        "source_pins_after_exact": True, "remote_verified": True, "scope": event["scope"]})
print(json.dumps({"head": head, "tree": tree, "git_metadata_count": 2513, "remote_verified": True,
                  "result_sha256": sha((E / "RESULT.json").read_bytes())}))
