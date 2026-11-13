"""Root-released one-attempt exact-container interruption via ORIGINAL pinned _kill."""
from pathlib import Path
from collections.abc import Sequence
from datetime import UTC, datetime
import ast
import hashlib
import json
import os
import subprocess
import sys
import time

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "root-remaining243-v1/interruption-v1"
F = R / ".claude/worktrees/p6-startup-remaining243"
T = F / "scripts/linux_gate.py"
TSHA = "5b8ddaebecac6c46640709f7defac341c64e4f2184d95b3a26497a33c4e907c0"
PREFIX = "7833ea38fa12"
LABEL = "DIAG-P6-STARTUP-REMAINING243-A"
H = "6022deb708bd66cd6e354048e1de45047edcab47"
TREE = "b2098f9a7b0535c08485cfd54bbcf538952bbb34"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
assert sys.argv[1:] == ["--execute-root-released-exact-original-cleanup"]
assert not E.exists()
E.mkdir()


def put(path: Path, value: object) -> None:
    with path.open("xb") as output:
        output.write((json.dumps(value, indent=2) + "\n").encode("utf-8"))


def call(name: str, args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[bytes]:
    done = subprocess.run(args, cwd=R, env=env, capture_output=True)
    (E / (name + ".stdout.log")).write_bytes(done.stdout)
    (E / (name + ".stderr.log")).write_bytes(done.stderr)
    put(E / (name + ".RESULT.json"), {"args": args, "exit": done.returncode,
                                     "stdout_sha256": sha(done.stdout), "stderr_sha256": sha(done.stderr)})
    if check and done.returncode:
        raise RuntimeError(name + " exit" + str(done.returncode))
    return done


format_text = ('{"id":{{json .Id}},"name":{{json .Name}},"running":{{json .State.Running}},'
               '"status":{{json .State.Status}},"label":{{json (index .Config.Labels "trader.linux-gate.label")}},'
               '"step":{{json (index .Config.Labels "trader.linux-gate.step")}},'
               '"source":{{range .Mounts}}{{if eq .Destination "/src"}}{{json .Source}}{{end}}{{end}}}')
result = {"utc": datetime.now(UTC).isoformat(), "workflow_pid": os.getpid(), "source_head": H, "source_tree": TREE,
          "container_prefix": PREFIX, "label": LABEL, "original_runner_sha256": TSHA,
          "original_timeout_s": 21600, "broker_lifetime_s": 21630,
          "classification": "ROOT_AUTHORIZED_INTERRUPTION_UNQUALIFIED_INCOMPLETE243_NOT_FULL_TEST_VERDICT",
          "action_attempted": False}
try:
    source = T.read_bytes()
    assert sha(source) == TSHA
    metadata = call("git-source", ["git", "-c", "core.fsmonitor=false", "-C", str(F), "rev-parse", "HEAD", "HEAD^{tree}"])
    assert metadata.stdout.decode("ascii").splitlines() == [H, TREE]
    original_before = json.loads((B / "root-remaining243-v1" / LABEL / "BEFORE.json").read_bytes())
    assert original_before["head"] == H and original_before["tree"] == TREE
    assert original_before["files"]["scripts/linux_gate.py"]["sha256"] == TSHA
    assert "deploy/router/bootstrap.toml" not in original_before["files"]
    inspected = call("container-before", ["docker", "inspect", "--format", format_text, PREFIX])
    before = json.loads(inspected.stdout)
    ident = before["id"]
    assert len(ident) == 64 and ident.startswith(PREFIX) and all(c in "0123456789abcdef" for c in ident)
    assert before["name"] == "/trader-linux-slot-0" and before["running"] is True and before["status"] == "running"
    assert before["label"] == LABEL and before["step"] == "pytest-A"
    source_path = before["source"].replace("\\", "/").lower()
    suffix = "users/nsdaa/crypto/.claude/worktrees/p6-startup-remaining243"
    assert source_path in {"c:/" + suffix, "/run/desktop/mnt/host/c/" + suffix, "/host_mnt/c/" + suffix}
    logs = call("fresh-full-live-log", ["docker", "logs", "--timestamps", ident])
    result["fresh_live_stdout_sha256"], result["fresh_live_stderr_sha256"] = sha(logs.stdout), sha(logs.stderr)
    result["container_full_id"] = ident
    result["identity_before"] = before
    # The full pinned original source supplies the actual cleanup functions and error class.
    tree = ast.parse(source.decode("utf-8"))
    wanted = [node for node in tree.body if (isinstance(node, ast.FunctionDef) and node.name in {"_docker", "_kill"})
              or (isinstance(node, ast.ClassDef) and node.name == "InfraError")]
    assert len(wanted) == 3
    namespace = {"subprocess": subprocess, "Sequence": Sequence, "QUICK_TIMEOUT_S": 120}
    exec(compile(ast.Module(body=wanted, type_ignores=[]), "<unchanged-pinned-original-linux-gate-cleanup>", "exec"), namespace)
    assert sha(T.read_bytes()) == TSHA
    again = call("container-immediate-before", ["docker", "inspect", "--format", format_text, ident])
    assert json.loads(again.stdout) == before
    put(E / "INTENT.json", {**result, "action": "UNCHANGED_ORIGINAL_linux_gate._kill(exact_full_container_id)",
                            "release": "Root explicit bounded throwaway test interruption", "not_done": "No wrapper/host process kill, no timeout/source mutation, no container exec or manual removal"})
    result["action_attempted"] = True
    namespace["_kill"](ident)
    result["original_kill_returned"] = True
    result["internal_docker_returncode"] = "Not exposed by original _kill; judge actual host outcome and verified exact-ID absence separately"
    assert sha(T.read_bytes()) == TSHA
    absent = False
    for attempt in range(20):
        ids = call("container-after-" + str(attempt), ["docker", "ps", "--all", "--no-trunc", "--filter", "id=" + ident, "--format", "{{.ID}}"])
        if not ids.stdout.strip():
            absent = True
            break
        time.sleep(0.5)
    labels = call("label-after", ["docker", "ps", "--all", "--no-trunc", "--filter", "label=trader.linux-gate.label=" + LABEL, "--format", "{{.ID}}"])
    result["exact_id_absent"] = absent
    result["original_label_absent"] = not labels.stdout.strip()
    result["source_tool_after_sha256"] = sha(T.read_bytes())
    assert absent and not labels.stdout.strip() and result["source_tool_after_sha256"] == TSHA
    result["exit"] = 0
    result["status"] = "ORIGINAL_CLEANUP_RETURNED_EXACT_CONTAINER_AND_LABEL_ABSENT_HOST_RUNNER_LEFT_TO_DRAIN"
except BaseException as error:
    result["exit"] = 2
    result["status"] = "HOLD_PRESERVE_ACTUAL_ACTION_STATE_NO_REPLAY"
    result["failure"] = {"type": type(error).__name__, "detail": str(error)}
put(E / "RESULT.json", result)
print(json.dumps({key: result.get(key) for key in ("exit", "status", "action_attempted", "container_full_id", "exact_id_absent", "original_label_absent")}))
print("RESULT_SHA256", sha((E / "RESULT.json").read_bytes()))
raise SystemExit(result["exit"])
