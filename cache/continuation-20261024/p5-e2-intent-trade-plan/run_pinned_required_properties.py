"""Run only selected E2 properties on immutable committed source with actual 10k statistics."""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
archive = Path(sys.argv[1]).resolve()
label = sys.argv[2]
nodes = sys.argv[3:]
assert archive.is_relative_to(ROOT / ".cache/continuation-20261024/linux-archives")
assert label.replace("-", "").isalnum() and nodes and len(nodes) == len(set(nodes))
manifest = json.loads((archive / "manifest.json").read_text(encoding="utf-8"))
source = archive / "source"
assert all(
    node.startswith("tests/")
    and "::test_" in node
    and (source / node.split("::", 1)[0]).is_file()
    for node in nodes
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def intact():
    return all(
        (source / name).is_file() and sha(source / name) == pin
        for name, pin in manifest["files"].items()
    )


assert intact()
assert sha(archive / "source.zip") == manifest["archive_sha256"]
out = archive / label
assert not out.exists(), "never overwrite prior evidence"
out.mkdir()
command = [
    sys.executable,
    "-I",
    str(source / "scripts/linux_gate.py"),
    "pytest",
    "--leg",
    "B",
    "--label",
    label,
    "--",
    "--hypothesis-profile=thorough",
    "--hypothesis-show-statistics",
    *nodes,
]
selection = {
    "head": manifest["head"],
    "pins": len(manifest["files"]),
    "zip_sha256": manifest["archive_sha256"],
    "nodes": nodes,
    "command": command,
    "gate_sha256": sha(source / "scripts/linux_gate.py"),
    "conftest_sha256": sha(source / "tests/conftest.py"),
    "profile": "thorough",
    "database": "None per pinned conftest",
    "scope": "Required current-source OP1/OP2 trials only; no OP4 or whole gate replay",
    "autoretry": False,
    "actual_worktree_identity_claim": False,
}
(out / "selection.json").write_bytes((json.dumps(selection, indent=2) + "\n").encode())
print(json.dumps(selection), flush=True)
log = out / "run.log"
with log.open("w", encoding="utf-8") as handle:
    done = subprocess.run(command, cwd=source, stdout=handle, stderr=subprocess.STDOUT)
raw = log.read_text(encoding="utf-8")
headers = list(re.finditer(r"(?m)^(tests/[^\r\n]+::[^\r\n]+):\s*$", raw))
statistics = {}
for index, match in enumerate(headers):
    end = headers[index + 1].start() if index + 1 < len(headers) else len(raw)
    block = raw[match.end() : end]
    statistics[match[1]] = {
        "passing_examples": [
            int(n) for n in re.findall(r"(\d+) passing examples", block)
        ],
        "failing_examples": [
            int(n) for n in re.findall(r"(\d+) failing examples", block)
        ],
        "invalid_examples": [
            int(n) for n in re.findall(r"(\d+) invalid examples", block)
        ],
    }
proven = all(
    node in statistics
    and statistics[node]["passing_examples"]
    and max(statistics[node]["passing_examples"]) >= 10000
    and statistics[node]["failing_examples"]
    and all(n == 0 for n in statistics[node]["failing_examples"])
    for node in nodes
)
result = {
    **selection,
    "exit": done.returncode,
    "source_unchanged": intact(),
    "zip_unchanged": sha(archive / "source.zip") == manifest["archive_sha256"],
    "statistics": statistics,
    "required_valid_10000_each_proven": bool(proven),
    "raw_sha256": sha(log),
    "wholeE2_or_phase_acceptance": False,
}
(out / "result.json").write_bytes((json.dumps(result, indent=2) + "\n").encode())
print(json.dumps(result), flush=True)
print(raw[-12000:], flush=True)
accepted = proven and result["source_unchanged"] and result["zip_unchanged"]
raise SystemExit(done.returncode if done.returncode else (0 if accepted else 1))
