"""Git-object-only proof of the actual disposition merge; no product imports or runtime."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

BASE = "e0c10669109c7e1dc6a8dc187b2ff7910f46bac0"
PRIOR = "1b840f3e65ce0aea406ccbe8e527936cc9a8e796"
INCOMING = "bf5a53f5c4c49368203296eec7c5d4f1e86b4d9d"
ACTUAL = "d9e9a9a04cc279dba4cfe2236d7296b07044f8e4"
OUT = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/p6-cli-disposition-adoption-01a20b61/actual-join-d9e9-v1")


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                          env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout


def apply_exact_hunks(original, patch):
    hunks = []
    for line in patch.splitlines(keepends=True):
        if line.startswith(b"@@ "):
            hunks.append(([], []))
        elif hunks:
            if line.startswith(b" "):
                hunks[-1][0].append(line[1:])
                hunks[-1][1].append(line[1:])
            elif line.startswith(b"-"):
                hunks[-1][0].append(line[1:])
            elif line.startswith(b"+"):
                hunks[-1][1].append(line[1:])
            else:
                raise RuntimeError("Unexpected source patch line")
    if len(hunks) != 3:
        raise RuntimeError("Expected the original three additive gate hunks")
    for old, new in hunks:
        before, after = b"".join(old), b"".join(new)
        if original.count(before) != 1:
            raise RuntimeError("Each source context must match exactly once")
        original = original.replace(before, after, 1)
    return original


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    if args.head != ACTUAL or git(args.repo, "rev-parse", "HEAD").decode().strip() != ACTUAL:
        raise RuntimeError("This proof names only the actual d9e9 merge")
    gate = "scripts/linux_gate.py"
    patch = git(args.repo, "diff", "--no-ext-diff", "--unified=3", BASE, INCOMING, "--", gate)
    prior = git(args.repo, "show", f"{PRIOR}:{gate}")
    actual = git(args.repo, "show", f"{ACTUAL}:{gate}")
    if apply_exact_hunks(prior, patch) != actual:
        raise RuntimeError("Actual gate differs from exact incoming delta on the existing carrier")
    files = [gate, "scripts/linux_cli_incident_retire.py",
             "tests/unit/scaffold/test_linux_gate_retire.py",
             "tests/unit/scaffold/test_linux_cli_incident_retire.py"]
    for path in files[1:]:
        if git(args.repo, "show", f"{ACTUAL}:{path}") != git(args.repo, "show", f"{INCOMING}:{path}"):
            raise RuntimeError(f"Unexpected disposition byte delta: {path}")
    result = {"status": "EXACT_CONTEXTUAL_UNION", "actual": ACTUAL, "prior": PRIOR,
              "incoming": INCOMING, "incoming_base": BASE, "gate_hunks": 3,
              "gate_prior_bytes_preserved": True, "other_disposition_files_exact": 3,
              "files": {path: hashlib.sha256(git(args.repo, "show", f"{ACTUAL}:{path}")).hexdigest() for path in files},
              "runtime_launched": False, "qualifying": False}
    OUT.mkdir(parents=True, exist_ok=True)
    artifacts = {"incoming-gate.patch": patch,
                 "inherited-gate-delta.patch": git(args.repo, "diff", "--no-ext-diff", "--unified=3", INCOMING, ACTUAL, "--", gate),
                 "source-proof.json": (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()}
    for name, data in artifacts.items():
        path = OUT / name
        if path.exists():
            if path.read_bytes() != data:
                raise RuntimeError("Preserve existing source proof")
        else:
            path.write_bytes(data)
    print(json.dumps({"status": result["status"], "artifact": str(OUT / "source-proof.json"),
                      "sha256": hashlib.sha256(artifacts["source-proof.json"]).hexdigest()}))


if __name__ == "__main__":
    main()
