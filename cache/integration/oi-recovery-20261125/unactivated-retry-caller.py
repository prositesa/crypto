"""Retry only ordinary lock/network refusals after the reviewed release is ready."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

CANON = Path("C:/Users/NSDAA/CRYPTO")
AREA = CANON / ".cache/integration/oi-recovery-20261125"
WF = CANON / "_wf/recorder-health-20261125"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--merged-commit", required=True)
args = parser.parse_args()
assert len(args.merged_commit) == 40 and all(c in "0123456789abcdef" for c in args.merged_commit)
assert not (AREA / "deployment-result.json").exists()
attempt = 0


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def child(name, command):
    stdout = AREA / (name + ".stdout.txt")
    stderr = AREA / (name + ".stderr.txt")
    with stdout.open("xb") as out, stderr.open("xb") as err:
        process = subprocess.Popen(command, cwd=CANON, stdout=out, stderr=err,
                                   creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        with (AREA / (name + "-process.json")).open("xb") as stream:
            stream.write(json.dumps({"pid": process.pid, "terminal": False}).encode())
        code = process.wait()
    body = {"pid": process.pid, "terminal": True, "code": code,
            "stdout_sha256": sha(stdout), "stderr_sha256": sha(stderr)}
    with (AREA / (name + "-terminal.json")).open("xb") as stream:
        stream.write((json.dumps(body, indent=2) + "\n").encode())
    return code, stderr.read_text(encoding="utf-8", errors="replace")


while True:
    attempt += 1
    name = f"official-deploy-r{attempt}"
    print("ATTEMPT", attempt, "fresh readonly owner observation", flush=True)
    code, error = child(name + "-observe", [sys.executable, "-I", str(WF / "capture_oi_runtime.py"), name])
    if code in (124, 255):
        print("RETRY ordinary bounded SSH refusal", code, flush=True)
        time.sleep(10)
        continue
    if code:
        print("STOP readonly observation failed", code, flush=True)
        raise SystemExit(code)
    code, error = child(name + "-activate", [sys.executable, "-I", str(WF / "activate_oi_metadata.py"),
                        "--merged-commit", args.merged_commit, "--runtime", str(AREA / (name + ".json"))])
    if code == 0:
        result = json.loads((AREA / "deployment-result.json").read_bytes())
        assert result["official_call_returned"] is True and result["code"] == 0
        print("COMPLETE original official deploy returned0 on attempt", attempt, flush=True)
        break
    proof = json.loads((AREA / "metadata-candidate-proof.json").read_bytes())
    lock_only = ("LockBusyError" in error and "sync lock is held" in error
                 and not (AREA / "metadata-activation.json").exists()
                 and sha(CANON / ".cache/sync-router/public_release_receipts.py") == proof["original_guard_sha256"]
                 and sha(CANON / ".cache/sync-router/manifest.json") == proof["original_manifest_sha256"])
    if not lock_only:
        print("STOP non-lock official refusal; inspect preserved terminal files", code, flush=True)
        raise SystemExit(code)
    print("RETRY original shared lock remains owned; no activation or lock break", flush=True)
    time.sleep(10)
