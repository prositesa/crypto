"""Preflight the RSS fix using original added-line analysis and unchanged AST guard only."""

import argparse
import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess


C = Path("C:/Users/NSDAA/CRYPTO")
ROOT = C / ".claude/worktrees/p6-phase-join-01a20b61"
O = C / ".cache/integration/p6-completion-driver-01a20b61/rss-pin-repair-v2"
BASE = "17bf27b677050d2cad122af024bd452a0dfe43f0"
BEFORE = "7e6c3ffa6d8d61d6e576e802e06cc7282da6b076"
FIXTURE = "tests/unit/deploy/test_brain_spawn_helper.py"
CONSUMER = "scripts/linux_si9_root_control.py"

parser = argparse.ArgumentParser()
parser.add_argument("--repo", type=Path, required=True)
parser.add_argument("--head", required=True)
args = parser.parse_args()
assert args.repo.resolve(strict=True) == ROOT.resolve(strict=True)


def git(*arguments):
    return subprocess.check_output(["git", "-C", str(ROOT), *arguments])


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


assert git("rev-parse", "HEAD").decode().strip() == args.head
for path in (FIXTURE, CONSUMER):
    assert (ROOT / path).read_bytes() == git("show", args.head + ":" + path)
for name, digest in (("pregate", "15fdb4338dc02e17cba0b00d64136e00f155c1128cb9985a9556f00923d093cc"),
                     ("self_oracle_guard", "5aff8559cd87590efde3e560037cbec1d1a07af75e038e86ea2b70b329d54585")):
    path = C / ("_wf/claude-85437152/" + name + ".py")
    assert sha(path.read_bytes()) == digest
    spec = importlib.util.spec_from_file_location("original_workflow_" + name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if name == "pregate":
        pregate = module
    else:
        guard = module
records = {}
for revision in (BEFORE, args.head):
    diff = git("diff", "-U0", "--no-color", BASE, revision, "--", "*.py").decode("utf-8")
    added, _ = pregate.changed_python_lines(diff)
    tracked = set(git("ls-tree", "-r", "--name-only", revision).decode().splitlines())
    cache = {}

    def read_module(module):
        relative = module.replace(".", "/")
        for path in (relative + ".py", relative + "/__init__.py", "src/" + relative + ".py", "src/" + relative + "/__init__.py"):
            if path in tracked:
                if path not in cache:
                    cache[path] = git("show", revision + ":" + path).decode("utf-8")
                return cache[path]
        return None

    source = git("show", revision + ":" + FIXTURE).decode("utf-8")
    findings = guard.findings(source, FIXTURE, added[FIXTURE], read_module)
    records[revision] = {"fixture_sha256": sha(source.encode()), "original_added_line_numbers": sorted(added[FIXTURE]),
                         "unchanged_old886_not_in_added_lines": 886 not in added[FIXTURE],
                         "findings": findings}
assert records[BEFORE]["findings"] == [FIXTURE + ":3093: unpinned subject constant deploy.router.brain_spawn_helper.RSS_CAP_BYTES in fixture/row/oracle"]
assert records[args.head]["findings"] == []
assert all(row["unchanged_old886_not_in_added_lines"] for row in records.values())
fixture = git("show", args.head + ":" + FIXTURE)
consumer = ast.parse(git("show", args.head + ":" + CONSUMER))
pin = next(node.value.value for node in consumer.body if isinstance(node, ast.Assign)
           and any(isinstance(target, ast.Name) and target.id == "B6_FIXTURE_SHA256" for target in node.targets))
assert pin == sha(fixture)
proof = {"status": "ORIGINAL_ADDED_LINE_API_BEFORE_RED1_ACTUAL_DIRECT_AFTER_ZERO",
         "actual_head": args.head, "base": BASE, "records": records,
         "fixture_hash_consumer_exact": pin, "guard_or_scope_contract_changed": False,
         "whole_file_zero_findings_claimed": False, "product_import_or_test_runtime": False,
         "full_bounded_pregate_still_required": True,
         "dependent_commit_steps": "Existing checked_commit.py --preflight invokes this; any failure stops add/commit/push"}
raw = (json.dumps(proof, indent=2, sort_keys=True) + "\n").encode()
destination = O / "PURE-ADDED-SCOPE-API-PROOF.json"
if destination.exists():
    assert json.loads(destination.read_bytes()) == proof
    raw = destination.read_bytes()
else:
    destination.write_bytes(raw)
print(json.dumps({"status": proof["status"], "sha256": sha(raw), "before_findings": 1, "after_findings": 0, "head": args.head}))
