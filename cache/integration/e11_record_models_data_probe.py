"""Pure Domain synthetic DTO/codec preflight; no pytest or runtime/SQL import."""

import hashlib
import json
import pathlib
import subprocess
import sys
import types

root = pathlib.Path(
    "C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-train7-account-record-repair"
)
sys.path[:0] = [str(root / "src"), str(root)]
from tests.unit.brain import record_builders as current
from trader_domain.brain_records import (
    AccountOperationRecordV1,
    JournalEntry,
    RecordKind,
    read_entry,
)
from trader_domain.canonical_json import canonical_bytes

base = "b816e7822afe5e25ff0113178ca92c379f742cd6"
old_source = subprocess.check_output(
    ["git", "show", f"{base}:tests/unit/brain/record_builders.py"], cwd=root
)
old = types.ModuleType("record_builders_original_DATA")
exec(compile(old_source.decode("utf-8"), "record_builders_original_DATA", "exec"), old.__dict__)
before = old.sample_records()
after = current.sample_records()
assert list(after) == [*before, RecordKind.ACCOUNT_OPERATION]
old_bytes = {}
for kind, record in before.items():
    original = canonical_bytes(record.body())
    assert canonical_bytes(after[kind].body()) == original
    old_bytes[kind.value] = hashlib.sha256(original).hexdigest()
native = after[RecordKind.ACCOUNT_OPERATION]
assert type(native) is AccountOperationRecordV1
assert native.stage == "INTENT"
assert native.request is native.result is None
assert native.context_sha256 is native.start_nonce is None
entry = JournalEntry.seal("0" * 64, native)
assert read_entry(entry.line()) == entry
out = {
    "status": "PURE_HOST_SYNTHETIC_DOMAIN_MODELS_AND_CODEC_GREEN",
    "before_kinds": len(before),
    "after_kinds": len(after),
    "old_order_and_body_bytes_exact": True,
    "old_body_sha256": old_bytes,
    "new_kind": native.kind.value,
    "new_record_body_sha256": hashlib.sha256(canonical_bytes(native.body())).hexdigest(),
    "new_record_seal_read_roundtrip": True,
    "limits": [
        "No pytest or native execution",
        "No Runtime/SQL/operation owner or external service invoked",
        "Synthetic DTO/codec DATA is not a HUMAN operation, intent ownership or permission",
    ],
}
target = pathlib.Path(
    "C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/"
    "train7-pr142-inherited-repair-v1/account-record-fixtures-e11/"
    "RECORD_DOMAIN_DATA_MODEL_PROBE.json"
)
assert not target.exists()
target.write_bytes((json.dumps(out, indent=2) + "\n").encode("utf-8"))
print(out["status"], len(before), len(after))
print(hashlib.sha256(target.read_bytes()).hexdigest())
