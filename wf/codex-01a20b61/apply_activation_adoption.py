"""Apply only the verified contextual activation proposal to its owned branch."""

import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-activation-pipeline-01a20b61"
O = C / ".cache/integration/p6-activation-pipeline-01a20b61/adoption-v2"
HEAD = "f117aa7865138fcfa005559eb55981fce5250ddc"
ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}


def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True,
                          env=ENV).stdout


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    if git("rev-parse", "HEAD").decode().strip() != HEAD:
        raise RuntimeError("Current source head moved")
    if git("status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml"):
        raise RuntimeError("Preserve existing edits")
    rows = json.loads((O / "preparation.json").read_bytes())["files"]
    if len(rows) != 35 or any(row["status"].startswith("CONFLICT") for row in rows):
        raise RuntimeError("Contextual union is incomplete")
    ready = []
    for row in rows:
        path = row["path"]
        target = O / "source" / path
        raw = target.read_bytes()
        if sha(raw) != row["proposed_sha256"]:
            raise RuntimeError("Proposal changed: " + path)
        if b"<<<<<<< " in raw or b">>>>>>> " in raw:
            raise RuntimeError("Conflict marker refused")
        if path.endswith(".py"):
            ast.parse(raw, filename=path)
        output = W / path
        if row["status"] == "NEW_EXACT":
            if output.exists():
                raise RuntimeError("New output already exists")
        elif sha(output.read_bytes()) != row["before_sha256"]:
            raise RuntimeError("Checkout bytes differ from the claimed Git source: " + path)
        ready.append((output, raw))
    image = next(raw for path, raw in ready if path.as_posix().endswith("deploy/router/supervisor_image.py"))
    if image.count(b'mode = 0o555 if name == "brain_account_homes.py" else 0o644') != 1:
        raise RuntimeError("The accepted IMAGE mode fix was lost")
    # Every expected input was checked before the first checkout write.
    for path, raw in ready:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    git("diff", "--check")
    result = {"status": "APPLIED_CONTEXTUAL_35", "before_head": HEAD,
              "files": {row["path"]: row["proposed_sha256"] for row in rows},
              "current_image_0555_preserved": True, "runtime_launched": False}
    output = O / "adoption-result.json"
    with output.open("xb") as stream:
        stream.write((json.dumps(result, indent=2) + "\n").encode())
    print(json.dumps({"status": result["status"], "artifact": str(output),
                      "sha256": sha(output.read_bytes())}))


if __name__ == "__main__":
    main()
