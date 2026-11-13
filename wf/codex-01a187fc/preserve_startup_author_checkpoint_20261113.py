"""Commit one frozen author checkpoint with the three current HANDOFF surfaces."""
from pathlib import Path
import ast
import hashlib
import json
import os
import re
import subprocess
import sys

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
assert len(sys.argv) == 2
event_path = Path(sys.argv[1]).resolve()
assert event_path.is_relative_to(R / "_wf/codex-01a187fc")
event = json.loads(event_path.read_bytes())
cp_path = B / event["checkpoint"]
assert cp_path.is_relative_to(B)
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha(cp_path.read_bytes()) == event["checkpoint_sha256"]
cp = json.loads(cp_path.read_bytes())
assert event["source_key"] in {"source", "sources"}
source_rows = cp[event["source_key"]]
sha_format = event.get("sha_format", "row")
assert sha_format in {"row", "string"}
expected_hashes = {n: (v["sha256"] if sha_format == "row" else v) for n, v in source_rows.items()}
assert re.fullmatch("[a-z0-9-]+", event["evidence"])
E = B / event["evidence"]
assert not E.exists()
assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=W).strip()
source = {n: (W / n).read_bytes() for n in source_rows}
assert all(sha(raw) == expected_hashes[n] for n, raw in source.items())
for n, raw in source.items():
    ast.parse(raw.decode("utf-8"), filename=n)
E.mkdir()
for n, raw in source.items():
    (E / (Path(n).stem + ".py")).write_bytes(raw)
hf = W / "docs/HANDOFF.md"
old = hf.read_bytes()
text = old.decode("utf-8")
paragraphs = text.split("\n\n")
current = [i for i, p in enumerate(paragraphs) if p.startswith("ANSWER ") and "CURRENTSTARTUP" in p]
assert len(current) == 1
paragraphs[current[0]] = event["now"]
text = "\n\n".join(paragraphs)
lines = text.splitlines()
rows = [i for i, line in enumerate(lines) if line.startswith("| P6 genuine current-account STARTUP STATUS vertical |")]
assert len(rows) == 1
lines[rows[0]] = event["row"]
summary_prefix = event.get("summary_prefix", "- حُفظت أول حزمة ربطSTATUS")
summaries = [i for i, line in enumerate(lines) if line.startswith(summary_prefix)]
assert len(summaries) == 1
lines[summaries[0]] = event["summary"]
text = "\n".join(lines) + "\n"
assert hf.read_bytes() == old
temp = hf.with_name(hf.name + ".root-cas-tmp")
assert not temp.exists()
temp.write_text(text, encoding="utf-8", newline="\n")
assert hf.read_bytes() == old
os.replace(temp, hf)
assert all((W / n).read_bytes() == raw for n, raw in source.items())
stage_sources = event.get("stage_sources", list(source))
assert stage_sources and len(stage_sources) == len(set(stage_sources)) and set(stage_sources) <= set(source)
extra_stage_files = event.get("extra_stage_files", [])
assert len(extra_stage_files) == len(set(extra_stage_files)) and set(extra_stage_files) <= {"AGENTS.md", "docs/spec/mistakes-ledger.md", "docs/spec/readme-answers.md"}
names = [*stage_sources, "docs/HANDOFF.md", *extra_stage_files]
subprocess.run(["git", "add", "--", *names], cwd=W, check=True)
assert set(subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=W).decode("utf-8").splitlines()) == set(names)
subprocess.run(["git", "commit", "-m", event["commit_message"]], cwd=W, check=True)
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W).decode().strip()
tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=W).decode().strip()
count = len(subprocess.check_output(["git", "ls-tree", "-r", "-z", "HEAD"], cwd=W).split(b"\0")) - 1
subprocess.run(["git", "push", "origin", "HEAD:refs/heads/codex/p6-current-status-startup"], cwd=W, check=True)
assert subprocess.check_output(["git", "ls-remote", "origin", "refs/heads/codex/p6-current-status-startup"], cwd=W).decode().split()[0] == head
result = {
    "head": head, "tree": tree, "git_metadata_count": count,
    "checkpoint": event["checkpoint"], "checkpoint_sha256": sha(cp_path.read_bytes()),
    "source": {n: sha(raw) for n, raw in source.items()}, "event_sha256": sha(event_path.read_bytes()),
    "remote_verified": True, "status": "WIP_SOURCE_ONLY_NO_ACCEPTANCE",
}
(E / "SOURCE_COMMIT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(result))
