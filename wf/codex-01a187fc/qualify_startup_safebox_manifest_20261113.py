"""Serialize only allowed FILE digests and two new FILE rows; no product imports."""
from pathlib import Path
import copy
import hashlib
import json
import tomllib

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "root-manifest-v1"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
frozen_path = B / "safebox-author-v1/final-source-v1/FROZEN.json"
assert sha(frozen_path.read_bytes()) == "f0da73968fc6bf91528233797fdb8a8451a64fa8026c3f61d35dd665f860d92c"
frozen = json.loads(frozen_path.read_bytes())
sources = frozen["sources"]
assert len(sources) == 12
assert all(sha((W / name).read_bytes()) == digest for name, digest in sources.items())
mf_name = "src/trader_safebox/data/MANIFEST.toml"
p = W / mf_name
old = p.read_bytes()
assert sha(old) == "446f06af5281becae4c5bd1c5b330393ef1de9086c15ff6adae219d8ed641b51"
doc = tomllib.loads(old.decode("utf-8"))
rows = doc["file"]
by_path = {row["path"]: row for row in rows}
assert len(by_path) == len(rows) == 319
locks = sorted((W / "deps/locks").glob("*.lock"))
assert len(locks) == 7
lock_hashes = {str(p.relative_to(W)).replace("\\", "/"): sha(p.read_bytes()) for p in locks}
companion = "tests/safebox/attestd/test_current_account_status_protocol.py"
assert sha((W / companion).read_bytes()) == "1d29c5823ce759c78d2bdc795e79c6a2d2af085ed2ea1f34894db517e58345aa"
new_names = sorted(name for name in sources if name.startswith("tests/safebox/"))
assert len(new_names) == 2 and all(name not in by_path for name in new_names)
updates = {name: digest for name, digest in sources.items() if name not in new_names}
updates[companion] = sha((W / companion).read_bytes())
assert len(updates) == 11
assert all(by_path[name]["kind"] == "FILE" for name in updates)
assert not E.exists()
for name, row in by_path.items():
    assert name != "deploy/router/bootstrap.toml" and name != mf_name
    if name not in updates:
        assert sha((W / name).read_bytes()) == row["sha256"], name
text = old.decode("utf-8")
changes = []
for name, digest in updates.items():
    before = 'path = "' + name + '"\nkind = "FILE"\nsha256 = "' + by_path[name]["sha256"] + '"'
    after = 'path = "' + name + '"\nkind = "FILE"\nsha256 = "' + digest + '"'
    assert text.count(before) == 1
    text = text.replace(before, after, 1)
    changes.append((before, after))
append = "".join('\n\n[[file]]\npath = "' + name + '"\nkind = "FILE"\nsha256 = "' + sources[name] + '"\n'
                 for name in new_names)
text += append
expected = copy.deepcopy(doc)
for row in expected["file"]:
    if row["path"] in updates:
        row["sha256"] = updates[row["path"]]
expected["file"].extend({"path": name, "kind": "FILE", "sha256": sources[name]} for name in new_names)
after_doc = tomllib.loads(text)
assert after_doc == expected and len(after_doc["file"]) == 321
inverse = text[:-len(append)]
for before, after in reversed(changes):
    assert inverse.count(after) == 1
    inverse = inverse.replace(after, before, 1)
assert inverse.encode("utf-8") == old
for row in after_doc["file"]:
    assert sha((W / row["path"]).read_bytes()) == row["sha256"], row["path"]
assert {name: sha((W / name).read_bytes()) for name in lock_hashes} == lock_hashes
E.mkdir()
(E / "BASELINE_MANIFEST.toml").write_bytes(old)
p.write_text(text, encoding="utf-8", newline="\n")
assert tomllib.loads(p.read_text(encoding="utf-8")) == expected
result = {
    "scope": "HOST_METADATA_ONLY_NO_EXECUTION_OR_ACCEPTANCE",
    "path": mf_name, "before_sha256": sha(old), "after_sha256": sha(p.read_bytes()),
    "old_rows": 319, "new_rows": 321, "updated_FILE_hashes": updates,
    "new_FILE_rows": {n: sources[n] for n in new_names},
    "whole_byte_inverse_exact": True,
    "deep_TOML_only_declared_FILE_hashes_and_appended_FILE_rows": True,
    "all_PIN_INVARIANT_kinds_and_bound_data_order_unchanged": True,
    "all321_physical_public_file_hashes_exact": True,
    "all7_existing_lock_hashes_before_after_exact": lock_hashes,
    "next": "Preserve source19+Manifest and current HANDOFF; complete Core tests2 then full integrated pre-gate",
}
(E / "PROOF.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({k: result[k] for k in ("before_sha256", "after_sha256", "old_rows", "new_rows", "whole_byte_inverse_exact")}))
