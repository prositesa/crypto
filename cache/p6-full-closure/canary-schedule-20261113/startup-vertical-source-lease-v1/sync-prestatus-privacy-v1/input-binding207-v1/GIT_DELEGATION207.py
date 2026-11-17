"""Bounded PR207 Git-delegation measurement only; no gate, tests or blob reader."""
from pathlib import Path
import hashlib
import json
import os
import subprocess

P = Path(__file__).parent
F = Path("C:/Users/NSDAA/CRYPTO/.cache/p56-sync-prestatus-cut207-c2a3")
SOURCE = "c2a3e78c6dfb3c6cc12811e27e8f2815c8f8362c"
TREE = "51fd0c2a1f18844531e71af71469d5be4ed912fe"
INDEX = "6e05f873344c41b587129ba950725ce9c51da7c64b3a481cbc733096f6a4cc67"
PATHS = ("tests/unit/scaffold/test_sync_state.py",)
KEYS = ("GIT_EXTERNAL_DIFF", "GIT_DIFF_OPTS", "GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_SYSTEM", "GIT_CONFIG_GLOBAL")
ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "PYTHONDONTWRITEBYTECODE": "1"}
CALLS = []


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def git(args, codes=(0,)):
    q = subprocess.run(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", str(F), *args],
                       capture_output=True, env=ENV)
    number = len(CALLS) + 1
    (P / f"git-{number:02d}.stdout").write_bytes(q.stdout)
    (P / f"git-{number:02d}.stderr").write_bytes(q.stderr)
    CALLS.append({"argv":args,"exit":q.returncode,"stdout_sha256":digest(q.stdout),"stderr_sha256":digest(q.stderr)})
    if q.returncode not in codes:
        raise RuntimeError("bounded Git command failed")
    return q


def context():
    identity = git(["rev-parse", "HEAD", "HEAD^{tree}"]).stdout.decode("ascii").splitlines()
    index = git(["ls-files", "--stage", "-z"]).stdout
    if identity != [SOURCE,TREE] or digest(index) != INDEX:
        raise RuntimeError("207 source/index identity changed")
    return {"head":identity[0],"tree":identity[1],"index_sha256":digest(index)}


record = {"status":"HOLD","source":{"head":SOURCE,"tree":TREE},"worktree":str(F),"calls":CALLS,
          "source_history_and_physical_qualification":"separate existing207 proofs; no repeated RAW", "no_gate_or_tests":True}
try:
    before = context()
    present = {key:bool(os.environ.get(key)) for key in KEYS}
    if any(present.values()):
        raise RuntimeError("external Git reader environment requires separate admission")
    external = git(["config", "--name-only", "--get-regexp", r"^(diff\.external|core\.attributesfile)$"], (0,1))
    if external.returncode != 1 or external.stdout:
        raise RuntimeError("external diff/attribute key names require separate admission")
    attributes = git(["check-attr", "-z", "--cached", "--all", "--", *PATHS]).stdout
    if not attributes.endswith(b"\0"):
        raise RuntimeError("incomplete attribute framing")
    fields = attributes[:-1].split(b"\0")
    if len(fields) % 3 or any(not field for field in fields):
        raise RuntimeError("invalid attribute framing")
    triples = [tuple(part.decode("utf-8") for part in fields[i:i+3]) for i in range(0,len(fields),3)]
    expected = [(PATHS[0],"text","auto"),(PATHS[0],"eol","lf")]
    if sorted(triples) != sorted(expected):
        raise RuntimeError("207 effective attributes differ from fixed public source contract")
    after = context()
    if before != after:
        raise RuntimeError("207 source/index changed during Git-delegation measurement")
    record.update(status="BOUNDED_GIT_DELEGATION207_MEASURED_NOT_PG_RELEASE",context_before=before,context_after=after,
                  environment_nonempty=present,external_key_names=[],effective_changed_test_attributes=triples,
                  attribute_raw_sha256=digest(attributes))
except BaseException as error:
    record["error"]={"type":type(error).__name__,"message":str(error)}
(P / "GIT_DELEGATION207.json").write_bytes((json.dumps(record,indent=2)+"\n").encode("utf-8"))
print(json.dumps({"status":record["status"],"error":record.get("error"),"calls":len(CALLS)}))
if record["status"]=="HOLD":
    raise SystemExit(1)
