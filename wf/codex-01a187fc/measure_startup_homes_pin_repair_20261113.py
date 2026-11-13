"""Preserve four measured dependency-pin inputs; no source/Git/HANDOFF mutation."""
from pathlib import Path
import ast
from datetime import UTC, datetime
import hashlib
import json
import os
import subprocess
import tomllib

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "root-homes-pin-repair-v1"
OLD_HOME = "e17a5a6ca2617b51ab48783c7fd4e100118cceec5e5d44502a211818fdd6d4a7"
NEW_HOME = "c0ede44bfcaa2e0fd85f273b07b6ddb8c12e6706c51f33bf6ce75d106335fa4b"
OLD_POLICY = "23f70ffaa64ccb26c9d3450585b559b1e5bcade11d8808d13d71beabc41e794e"
FILES = ["deploy/router/brain_root_policy.py", "tests/unit/deploy/test_brain_clock_daemon_relay.py",
         "tests/unit/deploy/test_brain_status_cancel_native.py", "tests/unit/deploy/test_image_context.py"]
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
E.mkdir()
env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
head = subprocess.check_output(["git", "-c", "core.fsmonitor=false", "rev-parse", "HEAD"], cwd=W, env=env).decode().strip()
assert head == "5776848ce364ecf0133b68c17c4b642e2ac971da"
assert not subprocess.check_output(["git", "-c", "core.fsmonitor=false", "status", "--porcelain"], cwd=W, env=env).strip()
assert sha((W / "deploy/router/brain_account_homes.py").read_bytes()) == NEW_HOME
mf_bytes = (W / "src/trader_safebox/data/MANIFEST.toml").read_bytes()
mf = tomllib.loads(mf_bytes.decode("utf-8"))
assert not set(FILES) & {row["path"] for row in mf["file"]}
sources = {name: (W / name).read_bytes() for name in FILES}
assert sha(sources[FILES[0]]) == OLD_POLICY
for name, raw in sources.items():
    ast.parse(raw.decode("utf-8"), filename=name)
    assert b"# FROZEN:" not in raw
    assert raw.count(OLD_HOME.encode("ascii")) == 1
    path = E / "BEFORE" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
new_policy = sources[FILES[0]].replace(OLD_HOME.encode("ascii"), NEW_HOME.encode("ascii"))
new_policy_sha = sha(new_policy)
assert new_policy.replace(NEW_HOME.encode("ascii"), OLD_HOME.encode("ascii")) == sources[FILES[0]]
transitive = [name for name, raw in sources.items() if OLD_POLICY.encode("ascii") in raw]
assert transitive == FILES[1:3]
assert all(sources[name].count(OLD_POLICY.encode("ascii")) == 1 for name in transitive)
red = B / "root-final007-healthy6-orchestration-v1/pregate/RESULT.json"
red_bytes = red.read_bytes()
red_value = json.loads(red_bytes)
assert red_value["exit"] == 1 and red_value["included_RAW_and_all_metadata_before_after_exact"] is True
result = {"utc": datetime.now(UTC).isoformat(), "head": head, "scope_paths": FILES,
          "before": {name: {"sha256": sha(raw), "bytes": len(raw)} for name, raw in sources.items()},
          "homes_before": OLD_HOME, "homes_reviewed_current": NEW_HOME,
          "RootPolicy_before": OLD_POLICY, "RootPolicy_prospective_one_literal_sha256": new_policy_sha,
          "Homes_literal_occurrences_each": 1, "transitive_RootPolicy_literal_paths": transitive,
          "manifest_rows_for_four": [], "no_FROZEN_headers_in_four": True,
          "MF_sha256": sha(mf_bytes), "original_pregate_RED_sha256": sha(red_bytes),
          "boundary": "SI4.9 frozen kind/binding rules unchanged; these four are ordinary IMAGE/deploy source/tests, not named MF PIN or INVARIANT entries.",
          "status": "MEASURED_BEFORE_CLAIM_NO_SOURCE_OR_GIT_OR_HANDOFF_MUTATION"}
(E / "MEASUREMENT.json").write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"measurement_sha256": sha((E / "MEASUREMENT.json").read_bytes()),
                  "RootPolicy_candidate_sha256": new_policy_sha, "transitive_literals": 2, "source_changes": False}))
