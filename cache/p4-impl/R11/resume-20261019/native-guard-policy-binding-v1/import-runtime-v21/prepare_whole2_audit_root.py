"""Prepare an unchanged-ledger raw whole auditor for the repaired epoch, without running it."""
from pathlib import Path
import hashlib

here=Path(__file__).resolve().parent
original=here.parent/'audit_whole_root_01a16039.py'
assert hashlib.sha256(original.read_bytes()).hexdigest()=='4774eeb2eda149e215895064261d73b9561d4f688ba54e06fb16051a36e3fcda'
text=original.read_text(encoding='utf-8')
changes={
    "'whole-before-01a16039.json'":"'whole2-before.json'",
    "'whole-host-01a16039-receipt.json'":"'whole2-host-result.json'",
    "assert host['all969_tracked_bytes_unchanged'] and host['same_existing_memory2_unchanged'] and host['head_origin_status_unchanged']":"assert host['all969_same2_snapshot970_hashonly_head_status_exact']",
    "assert host['known_ignored_app_setting_hash_only_and_complete_snapshot_inventory_stable']":"# The single host field above includes exact snapshot inventory and hash-only extra.",
    "here.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'":"here.parent.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'",
    "'.cache/linux-gate/R11-GUARD-BINDING/run-0001'":"'.cache/linux-gate/R11-GUARD-BINDING/run-0002'",
    "'passed': 24165":"'passed': 24169",
    "'whole-root-audit-01a16039-v1.json'":"'whole2-root-completed-audit.json'",
    "Guard risk policy custody component source epoch; not full R11, ENTRY, Linux vault/mail or economic acceptance.":"Guard import-purity/runtime metadata repair component source epoch; not full R11/ENTRY/native quality/vault/mail/economic acceptance. Original RED run0001 retained."
}
for old,new in changes.items():
    assert text.count(old)==1,old
    text=text.replace(old,new)
out=here/'audit_whole2_root.py'
assert not out.exists()
compile(text,str(out),'exec')
out.write_text(text,encoding='utf-8')
print(hashlib.sha256(out.read_bytes()).hexdigest())
