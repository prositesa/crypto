from pathlib import Path
import copy
import hashlib
import json
import tomllib

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "root-manifest-denied-v2"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
frozen_path = B / "safebox-author-v1/rpc2-denied-implementation-v1/final-source-v1/FROZEN.json"
assert sha(frozen_path.read_bytes()) == "06a45f75d5552b0239f859b60e7e7d5fa996496b6dfdcc8f757adb62c1607123"
frozen = json.loads(frozen_path.read_bytes())
source = frozen["sources"]
assert len(source) == 12 and all(sha((W / n).read_bytes()) == v for n, v in source.items())
name = "src/trader_safebox/data/MANIFEST.toml"
p = W / name
old = p.read_bytes()
assert sha(old) == "62fadc2049a4829177a61abb91aeaa3e5d5c3a1fdf5b129c18087ffd9ac5a332"
doc = tomllib.loads(old.decode("utf-8"))
assert len(doc["file"]) == 321
rows = {row["path"]: row for row in doc["file"]}
updates = {n: digest for n, digest in source.items() if rows[n]["sha256"] != digest}
assert set(updates) == {
    "src/trader_safebox/attestd/status_core_rpc.py", "src/trader_safebox/attestd/status_current_wire.py",
    "src/trader_safebox/attestd/status_execution.py", "tests/safebox/attestd/test_current_status_context.py",
    "tests/safebox/attestd/test_current_status_native_execution.py",
}
assert all(rows[n]["kind"] == "FILE" for n in updates)
text = old.decode("utf-8")
changes = []
for n, digest in updates.items():
    a = 'path = "' + n + '"\nkind = "FILE"\nsha256 = "' + rows[n]["sha256"] + '"'
    b = 'path = "' + n + '"\nkind = "FILE"\nsha256 = "' + digest + '"'
    assert text.count(a) == 1
    text = text.replace(a, b, 1)
    changes.append((a, b))
expected = copy.deepcopy(doc)
for row in expected["file"]:
    if row["path"] in updates:
        row["sha256"] = updates[row["path"]]
assert tomllib.loads(text) == expected
inverse = text
for a, b in reversed(changes):
    assert inverse.count(b) == 1
    inverse = inverse.replace(b, a, 1)
assert inverse.encode("utf-8") == old
for row in expected["file"]:
    assert row["path"] != "deploy/router/bootstrap.toml"
    assert sha((W / row["path"]).read_bytes()) == row["sha256"], row["path"]
locks = {str(p.relative_to(W)).replace("\\", "/"): sha(p.read_bytes()) for p in sorted((W / "deps/locks").glob("*.lock"))}
original_locks = json.loads((B / "root-manifest-v1/PROOF.json").read_bytes())["all7_existing_lock_hashes_before_after_exact"]
assert locks == original_locks
assert not E.exists()
E.mkdir()
(E / "BASELINE_MANIFEST.toml").write_bytes(old)
p.write_text(text, encoding="utf-8", newline="\n")
proof = {"path": name, "before_sha256": sha(old), "after_sha256": sha(p.read_bytes()),
         "only5_FILE_hashes": updates, "all321_physical_file_hashes_exact": True, "whole_byte_inverse_exact": True,
         "all_other_TOML_fields_kinds_PIN_INVARIANT_order_exact": True, "all7_locks_exact": locks,
         "scope": "HOST_METADATA_ONLY_NO_RUNTIME_OR_COMPOSED_GATE_ACCEPTANCE"}
(E / "PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"after_sha256": proof["after_sha256"], "FILE_updates": len(updates), "rows": 321}))
